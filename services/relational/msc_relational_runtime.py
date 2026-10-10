"""Deterministic V2.2 relational runtime control plane.

This is the MSC-native equivalent of Learning Thor's cold-start execution plan,
feature registry, dashboard contract, and verified writeback lifecycle.

It deliberately separates orchestration from analytic engines. A stage may
return UNKNOWN/NO_OP/PARTIAL, but it may never disappear silently.
"""
from __future__ import annotations

import datetime
import hashlib
import json
import sqlite3
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable

from services.relational.msc_relational_calibration_store import RelationalCalibrationStore
from services.relational.msc_conversation_meter import ConversationMeterEngine
from services.relational.msc_target_language_word_of_day import (
    TargetLanguageWordOfDayEngine,
)
from services.relational.msc_language_retention_credit import (
    LanguageRetentionCreditEngine,
)
from services.relational.msc_vocabulary_weekly_state import (
    VocabularyWeeklyStateEngine,
)

SCHEMA = "MSC-RELATIONAL-RUNTIME-1.0"
BOOT_SCHEMA = "MSC-RELATIONAL-BOOT-RECEIPT-1.0"
BOOT_RUNTIME_STATE_SCHEMA = "MSC-RELATIONAL-BOOT-RUNTIME-STATE-1.0"
BOOT_READBACK_SCHEMA = "MSC-RELATIONAL-BOOT-READBACK-1.0"
ANALYTICS_BOOT_GATE_SCHEMA = "MSC-RELATIONAL-ANALYTICS-BOOT-GATE-1.0"
ANALYTICS_BOOT_GATE_ERROR = "MSC-RC-ANALYTICS-BOOT-GATE-001"
ORDERED_ANALYTIC_EXECUTION_SCHEMA = (
    "MSC-RELATIONAL-ORDERED-ANALYTIC-EXECUTION-1.0"
)
ORDERED_ANALYTIC_EXECUTION_ERROR = "MSC-RC-ANALYTIC-ORDER-001"
PERSISTENCE_PREPARE_SCHEMA = "MSC-RELATIONAL-PERSISTENCE-PREPARE-1.0"
PERSISTENCE_PREPARE_ERROR = "MSC-RC-PERSISTENCE-PREPARE-001"
PERSISTENCE_VALIDATION_SCHEMA = (
    "MSC-RELATIONAL-PERSISTENCE-VALIDATION-1.0"
)
PERSISTENCE_VALIDATION_ERROR = "MSC-RC-PERSISTENCE-VALIDATE-001"
PERSISTENCE_TRANSACTION_SCHEMA = "MSC-RELATIONAL-PERSISTENCE-TRANSACTION-1.0"
PERSISTENCE_TRANSACTION_ERROR = "MSC-RC-PERSISTENCE-COMMIT-001"
PERSISTENCE_READBACK_SCHEMA = "MSC-RELATIONAL-PERSISTENCE-READBACK-1.0"
PERSISTENCE_READBACK_ERROR = "MSC-RC-PERSISTENCE-READBACK-001"
HEALTH_RECONCILIATION_SCHEMA = "MSC-RELATIONAL-HEALTH-RECONCILIATION-1.0"
HEALTH_RECONCILIATION_ERROR = "GE2-STATE-RECONCILE-001"
RECEIPT_COHERENCE_SCHEMA = "MSC-RELATIONAL-RECEIPT-COHERENCE-1.0"
RECEIPT_COHERENCE_ERROR = "GE2-RECEIPT-COHERENCE-001"
PERSISTENCE_JOURNAL_SCHEMA = "MSC-RELATIONAL-PERSISTENCE-JOURNAL-1.0"
PERSISTENCE_JOURNAL_ERROR = "MSC-RC-PERSISTENCE-JOURNAL-001"
PERSISTENCE_JOURNAL_SOURCE_ERROR = "GE2-WRITE-RECEIPT-001"
PERSISTENCE_RETRY_SCHEMA = "MSC-RELATIONAL-PERSISTENCE-RETRY-1.0"
PERSISTENCE_RETRY_ERROR = "MSC-RC-PERSISTENCE-RETRY-001"
PERSISTENCE_RECOVERY_SCHEMA = "MSC-RELATIONAL-PERSISTENCE-RECOVERY-1.0"
PERSISTENCE_RECOVERY_ERROR = "MSC-RC-PERSISTENCE-RECOVERY-001"
PERSISTENCE_SOURCE_WRITEBACK_MISMATCH = "GE2-WRITEBACK-001"
PERSISTENCE_SOURCE_SUBENGINE_SCHEMA = "LT-GE-SUBENGINE-CONFIG-1.2"
PERSISTENCE_SOURCE_WRITEBACK_CONTRACT = (
    "Growth Engine V2 — Runtime Writeback Contract v1.2"
)
PERSISTENCE_SOURCE_COMMIT_SEQUENCE = [
    "PREPARE",
    "VALIDATE_DATES_HORIZONS_FEATURE_OUTPUTS",
    "COMMIT",
    "READBACK_VERIFY",
    "RECONCILE_HEALTH",
    "WRITE_RECEIPT",
]
PERSISTENCE_PREPARE_REQUIRED_INPUTS = [
    "staged_event_ledger",
    "staged_event_register",
    "staged_timeline_index",
    "staged_temporal_learning",
    "staged_feature_state",
    "staged_daily_state",
    "staged_runtime_state",
    "staged_health_state",
]
COLD_START_SOURCE_CONTRACT = (
    "Learning Thor Growth Engine V2 Cold-Start Runtime Contract v1.1"
)
WRITEBACK_SCHEMA = "MSC-RELATIONAL-WRITEBACK-RECEIPT-1.0"
SOURCE_HORIZON_SCHEMA = "MSC-SOURCE-HORIZON-1.0"
SENT_REPLY_LATENCY_SCHEMA = "MSC-RELATIONAL-SENT-REPLY-LATENCY-1.0"
SENT_REPLY_LATENCY_ERROR = "MSC-RC-SENT-REPLY-LATENCY-001"
SEEN_REPLY_LATENCY_SCHEMA = "MSC-RELATIONAL-SEEN-REPLY-LATENCY-1.0"
SEEN_REPLY_LATENCY_ERROR = "MSC-RC-SEEN-REPLY-LATENCY-001"
AVAILABILITY_CENSORING_SCHEMA = "MSC-RELATIONAL-AVAILABILITY-CENSORING-1.0"
AVAILABILITY_CENSORING_ERROR = "MSC-RC-AVAILABILITY-CENSORING-001"
SLEEP_WINDOW_SCHEMA = "MSC-RELATIONAL-SLEEP-WINDOW-1.0"
SLEEP_WINDOW_ERROR = "MSC-RC-SLEEP-WINDOW-001"
WORK_TRAINING_REGIME_SCHEMA = "MSC-RELATIONAL-WORK-TRAINING-REGIME-1.0"
WORK_TRAINING_REGIME_ERROR = "MSC-RC-WORK-TRAINING-REGIME-001"
TRAVEL_REGIME_SCHEMA = "MSC-RELATIONAL-TRAVEL-REGIME-1.0"
TRAVEL_REGIME_ERROR = "MSC-RC-TRAVEL-REGIME-001"
CROSS_DAY_BRANCH_SCHEMA = "MSC-RELATIONAL-CROSS-DAY-BRANCH-1.0"
CROSS_DAY_BRANCH_ERROR = "MSC-RC-CROSS-DAY-BRANCH-001"
DAY_ROLLOVER_SCHEMA = "MSC-RELATIONAL-DAY-ROLLOVER-1.0"
PRIOR_FORMAL_EOD_SCHEMA = "MSC-RELATIONAL-PRIOR-FORMAL-EOD-1.0"
DAILY_STATE_SCHEMA = "MSC-RELATIONAL-DAILY-STATE-1.0"
EVENT_REGISTER_SCHEMA = "MSC-RELATIONAL-CURRENT-DAY-EVENT-REGISTER-1.0"
NEXT_DAY_BOOT_CHECKPOINT_SCHEMA = "MSC-RELATIONAL-NEXT-DAY-BOOT-CHECKPOINT-1.0"
NEXT_DAY_BOOT_CHECKPOINT_ERROR = "MSC-RC-NEXT-DAY-CHECKPOINT-001"
CURRENT_HEADS_SCHEMA = "MSC-RELATIONAL-CURRENT-HEADS-1.0"
HEAD_SUPERSESSION_SCHEMA = "MSC-RELATIONAL-HEAD-SUPERSESSION-1.0"
ARTIFACT_RESOLVER_SCHEMA = "MSC-RELATIONAL-ARTIFACT-RESOLVER-1.0"
STALE_HEAD_SELF_HEAL_SCHEMA = "MSC-RELATIONAL-STALE-HEAD-SELF-HEAL-1.0"
BOOT_MANIFEST_SCHEMA = "MSC-RELATIONAL-BOOT-MANIFEST-1.0"
BOOT_MANIFEST_SOURCE_SCHEMA = "LT-GE-BOOT-MANIFEST-1.4"
DEFAULT_BOOT_MANIFEST_PATH = Path(__file__).with_name(
    "msc_relational_boot_manifest.json"
)
EXECUTION_PLAN_SCHEMA = "MSC-RELATIONAL-EXECUTION-PLAN-1.0"
EXECUTION_PLAN_SOURCE_SCHEMA = "LT-GE-EXECUTION-PLAN-1.0"
EXECUTION_PLAN_SOURCE_SHA256 = (
    "1409a079c2e04ff0dac2f1c0b5780f91ee69958503390b9a67ea8a56168eed56"
)
EXECUTION_PLAN_SOURCE_BYTES = 1723
DEFAULT_EXECUTION_PLAN_PATH = Path(__file__).with_name(
    "msc_relational_execution_plan.json"
)
FEATURE_REGISTRY_SCHEMA = "MSC-RELATIONAL-FEATURE-REGISTRY-1.0"
FEATURE_DISPATCH_SCHEMA = "MSC-RELATIONAL-FEATURE-DISPATCH-1.0"
NO_DATA_STATUS_SCHEMA = "MSC-RELATIONAL-NO-DATA-STATUS-1.0"
NO_DATA_REPORT_SCHEMA = "MSC-RELATIONAL-NO-DATA-REPORT-1.0"
DASHBOARD_SOURCE_SCHEMA = "LT-GE-DASHBOARD-SCHEMA-1.2"
DASHBOARD_SOURCE_SILENT_OMISSION_ERROR = "FAIL_GE2_DASH_CONTRACT_015"
NO_DATA_ALLOWED_STATUSES = [
    "UNKNOWN",
    "NO_OP",
    "NOT_APPLICABLE",
    "PARTIAL",
]
FEATURE_REGISTRY_SOURCE_SCHEMA = "LT-GE-FEATURE-REGISTRY-1.0"
FEATURE_REGISTRY_SOURCE_SHA256 = (
    "ca398aa9aa282916602e0039f1df7b080ddb60697b7c8a1dbabe81fd2265cfb7"
)
FEATURE_REGISTRY_SOURCE_BYTES = 4131
DEFAULT_FEATURE_REGISTRY_PATH = Path(__file__).with_name(
    "msc_relational_feature_registry.json"
)
FEATURE_REGISTRY_ALLOWED_NO_DATA_STATUSES = [
    "UNKNOWN",
    "NO_OP",
    "NOT_APPLICABLE",
    "PARTIAL",
]
FEATURE_REGISTRY_OWNER_ALIASES = {
    "GrowthLearningEngine": "growth_learning",
    "ActionSensor": "action_sensor",
    "CalibrationEngine": "calibration",
    "RelationshipStateEngine": "relationship_state",
    "TemporalEngine": "temporal",
}

EXECUTION_PLAN_HARD_GATE_STEPS = [
    "RESOLVE_LOCAL_DATE",
    "RESOLVE_PREVIOUS_FORMAL_EOD",
    "PROMOTE_FORMAL_EOD_HEAD",
    "CREATE_OR_LOAD_CURRENT_DAY_DAILY_STATE",
    "CREATE_OR_LOAD_CURRENT_DAY_EVENT_REGISTER",
    "INITIALIZE_OR_RESOLVE_CURRENT_TIMELINE_HEAD",
    "INITIALIZE_OR_RESOLVE_CURRENT_LIVE_WALL_HEAD",
    "RESOLVE_MASTER_WALL_OVERLAY",
    "RESOLVE_WEEKLY_GOALS_HEAD",
    "RESOLVE_CALIBRATION_STATE_HEAD",
    "WRITE_CURRENT_HEADS",
    "WRITE_RUNTIME_BOOT_STATE",
    "READBACK_VERIFY_BOOT_STATE",
    "WRITE_BOOT_RECEIPT",
]
EXECUTION_PLAN_ANALYTIC_SEQUENCE = [
    "LOAD_SOURCE_AND_CURSORS",
    "INGEST_NEW_OR_DIRTY_SOURCE",
    "BUILD_THOR_RUNTIME",
    "BUILD_ELLIE_OBSERVABLE_CONTEXT",
    "BUILD_SHARED_INTERFACE",
    "RUN_ACTION_SENSORS",
    "RUN_WALL_SENSORS",
    "RUN_BOUNDARY_GATES",
    "RUN_TEMPORAL_TRAJECTORY",
    "RUN_SENSOR_WALL_COCALIBRATION",
    "DISPATCH_ENABLED_FEATURES",
    "RUN_SIRIUS_SUSTAINABILITY",
    "GENERATE_GROWTH_CANDIDATES",
    "SCORE_AND_SELECT_OBJECTIVE",
    "RENDER_CANONICAL_DASHBOARD",
    "RENDER_MORNING_OPERATING_BRIEF",
]
EXECUTION_PLAN_POST_COMMIT_SEQUENCE = [
    "COMMIT_EVENT_LEDGER",
    "COMMIT_EVENT_REGISTER_CURSOR",
    "COMMIT_TIMELINE_INDEX",
    "COMMIT_TEMPORAL_LEARNING",
    "COMMIT_FEATURE_STATE",
    "COMMIT_DAILY_STATE",
    "COMMIT_RUNTIME_STATE",
    "COMMIT_HEALTH_STATE",
    "READBACK_VERIFY_ALL",
    "RECONCILE_HEALTH",
    "WRITE_FINAL_RUN_RECEIPT",
]
EXECUTION_PLAN_NATIVE_STAGE_ALIASES = {
    "BUILD_THOR_RUNTIME": "BUILD_ACTOR_RUNTIME",
    "BUILD_ELLIE_OBSERVABLE_CONTEXT":
        "BUILD_COUNTERPART_OBSERVABLE_CONTEXT",
}

BOOT_MANIFEST_REQUIRED_SERVICES = {
    "DayRolloverManager",
    "CurrentHeadResolver",
    "FeatureRuntimeManager",
    "RuntimePersistenceManager",
}
BOOT_MANIFEST_REQUIRED_FILE_KEYS = {
    "artifact_resolver",
    "feature_registry",
    "execution_plan",
    "subengine_config",
    "dashboard_schema",
    "eod_schema",
    "current_heads",
    "runtime_state",
    "timeline_index",
    "event_ledger",
    "temporal_learning",
    "calibration_state",
    "weekly_goals_template",
    "daily_state_template",
    "event_register_template",
    "writeback_state",
}
BOOT_MANIFEST_REQUIRED_SEQUENCE = [
    "LOAD_BOOT_MANIFEST",
    "LOAD_EXECUTION_PLAN",
    "RUN_PRE_ANALYTIC_BOOT_COMMIT",
    "VERIFY_BOOT_RECEIPT",
    "LOAD_FEATURE_REGISTRY",
    "VERIFY_REQUIRED_DEPENDENCIES",
    "LOAD_RUNTIME_AND_CURSORS",
    "LOAD_CALIBRATION_AND_TEMPORAL_STATE",
    "DISCOVER_NEW_OR_DIRTY_SOURCE",
    "RUN_ANALYTIC_SEQUENCE",
    "DISPATCH_ENABLED_FEATURES",
    "AUDIT_DASHBOARD_FIELD_BY_FIELD",
    "RUN_POST_COMMIT_SEQUENCE",
    "VERIFY_FINAL_RUNTIME_CONSISTENCY",
]

ALLOWED_STAGE_STATUSES = {
    "PASS",
    "PARTIAL",
    "NO_OP",
    "UNKNOWN",
    "NOT_APPLICABLE",
    "BLOCKED",
    "FAIL",
}

PRE_ANALYTIC_STAGES = [
    "LOAD_BOOT_MANIFEST",
    "LOAD_EXECUTION_PLAN",
    "RESOLVE_LOCAL_DATE",
    "RUN_ARTIFACT_RESOLVER_ANTI_STALENESS_CHECK",
    "RESOLVE_PREVIOUS_FORMAL_EOD",
    "PROMOTE_FORMAL_EOD_HEAD",
    "SELF_HEAL_STALE_RUNTIME_HEAD",
    "CREATE_OR_LOAD_CURRENT_DAY_DAILY_STATE",
    "CREATE_OR_LOAD_CURRENT_DAY_EVENT_REGISTER",
    "INITIALIZE_OR_RESOLVE_CURRENT_TIMELINE_HEAD",
    "INITIALIZE_OR_RESOLVE_CURRENT_LIVE_WALL_HEAD",
    "RESOLVE_MASTER_WALL_OVERLAY",
    "RESOLVE_WEEKLY_GOALS_HEAD",
    "RESOLVE_CALIBRATION_STATE_HEAD",
    "WRITE_CURRENT_HEADS",
    "WRITE_RUNTIME_BOOT_STATE",
    "READBACK_VERIFY_BOOT_STATE",
    "WRITE_BOOT_RECEIPT",
]

ANALYTIC_STAGES = [
    "LOAD_SOURCE_AND_CURSORS",
    "INGEST_NEW_OR_DIRTY_SOURCE",
    "BUILD_ACTOR_RUNTIME",
    "BUILD_COUNTERPART_OBSERVABLE_CONTEXT",
    "BUILD_SHARED_INTERFACE",
    "RUN_ACTION_SENSORS",
    "RUN_WALL_SENSORS",
    "RUN_BOUNDARY_GATES",
    "RUN_TEMPORAL_TRAJECTORY",
    "RUN_SENSOR_WALL_COCALIBRATION",
    "DISPATCH_ENABLED_FEATURES",
    "RUN_SIRIUS_SUSTAINABILITY",
    "GENERATE_GROWTH_CANDIDATES",
    "SCORE_AND_SELECT_OBJECTIVE",
    "RENDER_CANONICAL_DASHBOARD",
    "RENDER_MORNING_OPERATING_BRIEF",
]

BOOT_EXTENSION_STAGES = [
    "ENFORCE_ANALYTICS_BOOT_GATE",
    "LOAD_FEATURE_REGISTRY",
]

PERSISTENCE_STAGES = [
    "PREPARE",
    "VALIDATE_DATES_HORIZONS_FEATURE_OUTPUTS",
    "COMMIT_OR_ABORT",
]

POST_COMMIT_STAGES = [
    "COMMIT_EVENT_LEDGER",
    "COMMIT_EVENT_REGISTER_CURSOR",
    "COMMIT_TIMELINE_INDEX",
    "COMMIT_TEMPORAL_LEARNING",
    "COMMIT_FEATURE_STATE",
    "COMMIT_DAILY_STATE",
    "COMMIT_RUNTIME_STATE",
    "COMMIT_HEALTH_STATE",
    "READBACK_VERIFY_ALL",
    "RECONCILE_HEALTH",
    "WRITE_FINAL_RUN_RECEIPT",
]

FEATURE_REGISTRY = {
    "WEEKLY_BAND_CONSOLIDATION": {
        "owner": "growth_learning",
        "stateful": True,
        "dashboard_section": "WEEKLY_GROWTH_OBJECTIVE",
    },
    "AFF_LOCAL_ESCALATION": {
        "owner": "action_sensor",
        "stateful": True,
        "dashboard_section": "AFF_LOCAL_ESCALATION_AND_CONVERSATION_AFFORDANCE",
    },
    "CONVERSATION_INVITATION": {
        "owner": "action_sensor",
        "stateful": True,
        "dashboard_section": "AFF_LOCAL_ESCALATION_AND_CONVERSATION_AFFORDANCE",
    },
    "CONVERSATION_METER": {
        "owner": "action_sensor",
        "stateful": True,
        "dashboard_section": "AFF_LOCAL_ESCALATION_AND_CONVERSATION_AFFORDANCE",
        "guardrail": "today_only_derived_presentation_not_evidence",
    },
    "TARGET_LANGUAGE_WORD_OF_DAY": {
        "owner": "growth_learning",
        "stateful": True,
        "dashboard_section": "MORNING_OPERATING_BRIEF",
        "guardrail": "latvian_primary_german_secondary_no_english_vocab",
    },
    "LANGUAGE_RETENTION_CREDIT": {
        "owner": "growth_learning",
        "stateful": True,
        "dashboard_section": "MORNING_OPERATING_BRIEF",
        "guardrail": "credit_only_demonstrated_target_language_retention",
    },
    "VOCABULARY_WEEKLY_STATE": {
        "owner": "growth_learning",
        "stateful": True,
        "dashboard_section": "MORNING_OPERATING_BRIEF",
        "guardrail": "preserve_weekly_vocabulary_no_invention_thor_side_only",
    },
    "ETA_R_GIVEN_AFF": {
        "owner": "calibration",
        "stateful": True,
        "dashboard_section": "R_TRANSMISSION_METRICS",
        "guardrail": "observational_only_no_engineered_escalation",
    },
    "DC_OBS10": {
        "owner": "relationship_state",
        "stateful": True,
        "dashboard_section": "DC_DIAGNOSTIC_AND_RC_CONTROLLER",
        "guardrail": "not_probability_consent_or_hidden_desire",
    },
    "RC_NESTED_CONTROLLER_VIEW": {
        "owner": "relationship_state",
        "stateful": False,
        "dashboard_section": "DC_DIAGNOSTIC_AND_RC_CONTROLLER",
    },
    "LIVE_CALIBRATION_OVERLAY": {
        "owner": "calibration",
        "stateful": True,
        "dashboard_section": "CALIBRATION_LIVE_OVERLAY",
    },
    "CROSS_DAY_PENDING_BRANCH": {
        "owner": "temporal",
        "stateful": True,
        "dashboard_section": "TEMPORAL_CONTEXT_AND_WINDOWS",
    },
    "CROSS_CHANNEL_CONTEXT": {
        "owner": "temporal",
        "stateful": True,
        "dashboard_section": "TEMPORAL_CONTEXT_AND_WINDOWS",
    },
}

DASHBOARD_SECTIONS = [
    "BOOT_STATUS",
    "PRE_ANALYTIC_BOOT_RECEIPT",
    "DAY_ROLLOVER_STATUS",
    "CURRENT_HEADS",
    "DATA_HORIZONS",
    "SYSTEM_HEALTH",
    "ACTOR_RUNTIME",
    "COUNTERPART_OBSERVABLE_CONTEXT",
    "SHARED_INTERFACE",
    "R_S_ACTION_SENSORS",
    "RELATIONSHIP_WALL",
    "DC_DIAGNOSTIC_AND_RC_CONTROLLER",
    "BOUNDARY_AND_GATES",
    "TEMPORAL_CONTEXT_AND_WINDOWS",
    "TRAJECTORY_DELTA_VELOCITY_ACCELERATION",
    "AFF_LOCAL_ESCALATION_AND_CONVERSATION_AFFORDANCE",
    "R_TRANSMISSION_METRICS",
    "SENSOR_WALL_COCALIBRATION",
    "CALIBRATION_LIVE_OVERLAY",
    "WEEKLY_GROWTH_OBJECTIVE",
    "SIRIUS_SUSTAINABILITY",
    "GROWTH_CANDIDATE_COMPETITION",
    "SELECTED_OBJECTIVE",
    "UNKNOWNS_AND_CONFIDENCE",
    "MORNING_OPERATING_BRIEF",
    "PERSISTENCE_RESULT",
    "WRITEBACK_VERIFICATION",
    "FINAL_RUN_RECEIPT",
]


def utcnow() -> str:
    return datetime.datetime.now(datetime.timezone.utc).isoformat()


def _json(value: Any) -> str:
    return json.dumps(value, sort_keys=True, ensure_ascii=False, default=str)


def _decode(raw: str | None, default: Any) -> Any:
    if raw is None:
        return default
    try:
        return json.loads(raw)
    except Exception:
        return default


@dataclass
class StageResult:
    stage: str
    status: str
    detail: dict[str, Any]


class RelationalRuntimeController:
    def __init__(
        self,
        store: RelationalCalibrationStore,
        *,
        historian: Any | None = None,
        growth: Any | None = None,
        overlay: Any | None = None,
        boot_manifest_path: str | Path | None = None,
        execution_plan_path: str | Path | None = None,
        feature_registry_path: str | Path | None = None,
    ):
        self.store = store
        self.historian = historian
        self.growth = growth
        self.overlay = overlay
        self.conversation_meter = ConversationMeterEngine(store)
        self.target_language_word_of_day = TargetLanguageWordOfDayEngine(
            store
        )
        self.language_retention_credit = LanguageRetentionCreditEngine(
            store
        )
        self.vocabulary_weekly_state = VocabularyWeeklyStateEngine(
            store
        )
        self.boot_manifest_path = Path(
            boot_manifest_path or DEFAULT_BOOT_MANIFEST_PATH
        )
        self.execution_plan_path = Path(
            execution_plan_path or DEFAULT_EXECUTION_PLAN_PATH
        )
        self.feature_registry_path = Path(
            feature_registry_path or DEFAULT_FEATURE_REGISTRY_PATH
        )
        self._init_tables()

    def _init_tables(self) -> None:
        with self.store.connect() as c:
            c.executescript(
                """
                CREATE TABLE IF NOT EXISTS relational_runtime_heads (
                    relation_id TEXT PRIMARY KEY,
                    local_date TEXT NOT NULL,
                    prior_formal_eod_close_id TEXT,
                    formal_eod_close_id TEXT,
                    latest_event_sequence INTEGER NOT NULL,
                    latest_snapshot_id TEXT,
                    latest_forecast_id TEXT,
                    latest_boot_receipt_id TEXT,
                    latest_writeback_receipt_id TEXT,
                    latest_run_id TEXT,
                    status TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS relational_daily_states (
                    daily_state_id TEXT PRIMARY KEY,
                    relation_id TEXT NOT NULL,
                    local_date TEXT NOT NULL,
                    status TEXT NOT NULL,
                    prior_formal_eod_close_id TEXT,
                    prior_formal_eod_close_date TEXT,
                    prior_formal_eod_source_origin TEXT,
                    morning_telemetry_json TEXT NOT NULL,
                    objectives_json TEXT NOT NULL,
                    observations_json TEXT NOT NULL,
                    unknowns_json TEXT NOT NULL,
                    created_by_run_id TEXT,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    UNIQUE(relation_id,local_date)
                );
                CREATE INDEX IF NOT EXISTS idx_rel_daily_state
                    ON relational_daily_states(
                        relation_id,local_date DESC,status
                    );

                CREATE TABLE IF NOT EXISTS relational_current_day_event_registers (
                    event_register_id TEXT PRIMARY KEY,
                    relation_id TEXT NOT NULL,
                    local_date TEXT NOT NULL,
                    status TEXT NOT NULL,
                    packet_cursor_sequence INTEGER NOT NULL,
                    processed_horizon_sequence INTEGER NOT NULL,
                    packet_index_json TEXT NOT NULL,
                    created_by_run_id TEXT,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    UNIQUE(relation_id,local_date)
                );
                CREATE INDEX IF NOT EXISTS idx_rel_current_day_event_register
                    ON relational_current_day_event_registers(
                        relation_id,local_date DESC,status
                    );

                CREATE TABLE IF NOT EXISTS relational_canonical_head_state (
                    relation_id TEXT NOT NULL,
                    head_key TEXT NOT NULL,
                    head_id TEXT NOT NULL,
                    head_kind TEXT NOT NULL,
                    as_of TEXT,
                    source_origin TEXT,
                    first_seen_run_id TEXT NOT NULL,
                    last_seen_run_id TEXT NOT NULL,
                    first_seen_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    PRIMARY KEY(relation_id,head_key)
                );
                CREATE INDEX IF NOT EXISTS idx_rel_canonical_head_state
                    ON relational_canonical_head_state(
                        relation_id,head_key,updated_at DESC
                    );

                CREATE TABLE IF NOT EXISTS relational_head_supersessions (
                    supersession_id TEXT PRIMARY KEY,
                    relation_id TEXT NOT NULL,
                    head_key TEXT NOT NULL,
                    superseded_head_id TEXT NOT NULL,
                    superseding_head_id TEXT NOT NULL,
                    superseded_head_kind TEXT NOT NULL,
                    superseding_head_kind TEXT NOT NULL,
                    superseded_as_of TEXT,
                    superseding_as_of TEXT,
                    superseded_source_origin TEXT,
                    superseding_source_origin TEXT,
                    trigger_run_id TEXT NOT NULL,
                    reason TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_rel_head_supersession
                    ON relational_head_supersessions(
                        relation_id,head_key,created_at DESC
                    );

                CREATE TABLE IF NOT EXISTS relational_runtime_head_repairs (
                    repair_id TEXT PRIMARY KEY,
                    relation_id TEXT NOT NULL,
                    pointer_key TEXT NOT NULL,
                    stale_head_id TEXT,
                    stale_head_date TEXT,
                    authoritative_head_id TEXT NOT NULL,
                    authoritative_head_date TEXT NOT NULL,
                    authoritative_source_origin TEXT NOT NULL,
                    trigger_run_id TEXT NOT NULL,
                    repair_reason TEXT NOT NULL,
                    source_error_code TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_rel_runtime_head_repairs
                    ON relational_runtime_head_repairs(
                        relation_id,pointer_key,created_at DESC
                    );

                CREATE TABLE IF NOT EXISTS relational_runtime_artifact_catalog (
                    artifact_id TEXT PRIMARY KEY,
                    relation_id TEXT NOT NULL,
                    artifact_key TEXT NOT NULL,
                    version TEXT NOT NULL,
                    semantic_schema TEXT NOT NULL,
                    status TEXT NOT NULL,
                    compatibility_marker TEXT NOT NULL,
                    precedence INTEGER NOT NULL,
                    as_of TEXT,
                    source_ref TEXT NOT NULL,
                    required_for_boot INTEGER NOT NULL,
                    metadata_json TEXT NOT NULL,
                    registered_at TEXT NOT NULL,
                    UNIQUE(
                        relation_id,artifact_key,version,source_ref
                    )
                );
                CREATE INDEX IF NOT EXISTS idx_rel_runtime_artifact_catalog
                    ON relational_runtime_artifact_catalog(
                        relation_id,artifact_key,precedence DESC,
                        as_of DESC,registered_at DESC
                    );

                CREATE TABLE IF NOT EXISTS relational_runtime_runs (
                    run_id TEXT PRIMARY KEY,
                    relation_id TEXT NOT NULL,
                    local_date TEXT NOT NULL,
                    mode TEXT NOT NULL,
                    status TEXT NOT NULL,
                    source_horizon_sequence INTEGER NOT NULL,
                    boot_receipt_id TEXT,
                    writeback_receipt_id TEXT,
                    error_code TEXT,
                    started_at TEXT NOT NULL,
                    completed_at TEXT,
                    metadata_json TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_rel_runtime_runs
                    ON relational_runtime_runs(relation_id,started_at DESC);

                CREATE TABLE IF NOT EXISTS relational_stage_results (
                    run_id TEXT NOT NULL,
                    phase TEXT NOT NULL,
                    ordinal INTEGER NOT NULL,
                    stage TEXT NOT NULL,
                    status TEXT NOT NULL,
                    detail_json TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    PRIMARY KEY(run_id,phase,stage)
                );

                CREATE TABLE IF NOT EXISTS relational_feature_results (
                    run_id TEXT NOT NULL,
                    feature_key TEXT NOT NULL,
                    owner TEXT NOT NULL,
                    status TEXT NOT NULL,
                    output_json TEXT NOT NULL,
                    dashboard_section TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    PRIMARY KEY(run_id,feature_key)
                );

                CREATE TABLE IF NOT EXISTS relational_dashboard_audit (
                    run_id TEXT NOT NULL,
                    section_key TEXT NOT NULL,
                    status TEXT NOT NULL,
                    payload_json TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    PRIMARY KEY(run_id,section_key)
                );

                CREATE TABLE IF NOT EXISTS relational_runtime_receipts (
                    receipt_id TEXT PRIMARY KEY,
                    relation_id TEXT NOT NULL,
                    run_id TEXT NOT NULL,
                    receipt_kind TEXT NOT NULL,
                    status TEXT NOT NULL,
                    payload_json TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS relational_persistence_prepares (
                    prepare_id TEXT PRIMARY KEY,
                    relation_id TEXT NOT NULL,
                    run_id TEXT NOT NULL UNIQUE,
                    status TEXT NOT NULL,
                    staged_writes_json TEXT NOT NULL,
                    component_hashes_json TEXT NOT NULL,
                    prepare_sha256 TEXT NOT NULL,
                    validation_status TEXT NOT NULL,
                    commit_decision TEXT NOT NULL,
                    commit_applied INTEGER NOT NULL,
                    readback_verified INTEGER NOT NULL,
                    metadata_json TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_rel_persistence_prepares
                    ON relational_persistence_prepares(
                        relation_id,created_at DESC
                    );

                CREATE TABLE IF NOT EXISTS relational_persistence_validations (
                    validation_id TEXT PRIMARY KEY,
                    prepare_id TEXT NOT NULL UNIQUE,
                    relation_id TEXT NOT NULL,
                    run_id TEXT NOT NULL UNIQUE,
                    status TEXT NOT NULL,
                    checks_json TEXT NOT NULL,
                    failures_json TEXT NOT NULL,
                    validation_sha256 TEXT NOT NULL,
                    metadata_json TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_rel_persistence_validations
                    ON relational_persistence_validations(
                        relation_id,created_at DESC
                    );

                CREATE TABLE IF NOT EXISTS relational_persistence_transactions (
                    transaction_id TEXT PRIMARY KEY,
                    prepare_id TEXT NOT NULL UNIQUE,
                    validation_id TEXT NOT NULL UNIQUE,
                    relation_id TEXT NOT NULL,
                    run_id TEXT NOT NULL UNIQUE,
                    decision TEXT NOT NULL,
                    status TEXT NOT NULL,
                    prepare_sha256 TEXT NOT NULL,
                    validation_sha256 TEXT NOT NULL,
                    component_hashes_json TEXT NOT NULL,
                    applied_components_json TEXT NOT NULL,
                    before_state_json TEXT NOT NULL,
                    after_state_json TEXT NOT NULL,
                    transaction_sha256 TEXT NOT NULL,
                    error_code TEXT,
                    metadata_json TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_rel_persistence_transactions
                    ON relational_persistence_transactions(
                        relation_id,created_at DESC
                    );

                CREATE TABLE IF NOT EXISTS relational_persistence_readbacks (
                    readback_id TEXT PRIMARY KEY,
                    transaction_id TEXT NOT NULL UNIQUE,
                    prepare_id TEXT NOT NULL UNIQUE,
                    validation_id TEXT NOT NULL UNIQUE,
                    relation_id TEXT NOT NULL,
                    run_id TEXT NOT NULL UNIQUE,
                    status TEXT NOT NULL,
                    checks_json TEXT NOT NULL,
                    failures_json TEXT NOT NULL,
                    source_errors_json TEXT NOT NULL,
                    component_hashes_json TEXT NOT NULL,
                    readback_sha256 TEXT NOT NULL,
                    metadata_json TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_rel_persistence_readbacks
                    ON relational_persistence_readbacks(
                        relation_id,created_at DESC
                    );

                CREATE TABLE IF NOT EXISTS relational_health_reconciliations (
                    reconciliation_id TEXT PRIMARY KEY,
                    readback_id TEXT NOT NULL UNIQUE,
                    transaction_id TEXT NOT NULL UNIQUE,
                    relation_id TEXT NOT NULL,
                    run_id TEXT NOT NULL UNIQUE,
                    status TEXT NOT NULL,
                    component_statuses_json TEXT NOT NULL,
                    pending_live_validation_json TEXT NOT NULL,
                    checks_json TEXT NOT NULL,
                    failures_json TEXT NOT NULL,
                    reconciliation_sha256 TEXT NOT NULL,
                    error_code TEXT,
                    metadata_json TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_rel_health_reconciliations
                    ON relational_health_reconciliations(
                        relation_id,created_at DESC
                    );

                CREATE TABLE IF NOT EXISTS relational_receipt_coherences (
                    coherence_id TEXT PRIMARY KEY,
                    receipt_id TEXT NOT NULL UNIQUE,
                    relation_id TEXT NOT NULL,
                    run_id TEXT NOT NULL UNIQUE,
                    status TEXT NOT NULL,
                    runtime_latest_verified_receipt TEXT,
                    writeback_latest_commit_receipt_id TEXT,
                    checks_json TEXT NOT NULL,
                    failures_json TEXT NOT NULL,
                    coherence_sha256 TEXT NOT NULL,
                    error_code TEXT,
                    metadata_json TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_rel_receipt_coherences
                    ON relational_receipt_coherences(
                        relation_id,created_at DESC
                    );

                CREATE TABLE IF NOT EXISTS relational_persistence_journal (
                    entry_id TEXT PRIMARY KEY,
                    relation_id TEXT NOT NULL,
                    run_id TEXT NOT NULL,
                    sequence INTEGER NOT NULL,
                    record_type TEXT NOT NULL,
                    receipt_id TEXT,
                    transaction_id TEXT,
                    status TEXT NOT NULL,
                    record_json TEXT NOT NULL,
                    previous_entry_sha256 TEXT,
                    entry_sha256 TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    UNIQUE(relation_id,sequence)
                );
                CREATE INDEX IF NOT EXISTS idx_rel_persistence_journal
                    ON relational_persistence_journal(
                        relation_id,sequence DESC
                    );
                CREATE INDEX IF NOT EXISTS idx_rel_persistence_journal_run
                    ON relational_persistence_journal(
                        run_id,sequence
                    );

                CREATE TABLE IF NOT EXISTS relational_persistence_idempotency (
                    idempotency_key TEXT PRIMARY KEY,
                    relation_id TEXT NOT NULL,
                    run_id TEXT NOT NULL UNIQUE,
                    prepare_id TEXT NOT NULL UNIQUE,
                    transaction_id TEXT NOT NULL UNIQUE,
                    durable_decision TEXT NOT NULL,
                    transaction_sha256 TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_rel_persistence_idempotency
                    ON relational_persistence_idempotency(
                        relation_id,created_at DESC
                    );

                CREATE TABLE IF NOT EXISTS relational_persistence_retries (
                    idempotency_key TEXT PRIMARY KEY,
                    retry_id TEXT NOT NULL UNIQUE,
                    relation_id TEXT NOT NULL,
                    run_id TEXT NOT NULL UNIQUE,
                    transaction_id TEXT NOT NULL UNIQUE,
                    durable_decision TEXT NOT NULL,
                    outcome TEXT NOT NULL,
                    result_json TEXT NOT NULL,
                    result_sha256 TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_rel_persistence_retries
                    ON relational_persistence_retries(
                        relation_id,created_at DESC
                    );

                CREATE TABLE IF NOT EXISTS relational_persistence_recoveries (
                    recovery_id TEXT PRIMARY KEY,
                    idempotency_key TEXT NOT NULL UNIQUE,
                    relation_id TEXT NOT NULL,
                    run_id TEXT NOT NULL UNIQUE,
                    transaction_id TEXT NOT NULL UNIQUE,
                    durable_decision TEXT NOT NULL,
                    outcome TEXT NOT NULL,
                    completed INTEGER NOT NULL,
                    result_json TEXT NOT NULL,
                    result_sha256 TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_rel_persistence_recoveries
                    ON relational_persistence_recoveries(
                        relation_id,created_at DESC
                    );

                CREATE TABLE IF NOT EXISTS relational_committed_component_state (
                    relation_id TEXT NOT NULL,
                    component_key TEXT NOT NULL,
                    run_id TEXT NOT NULL,
                    transaction_id TEXT NOT NULL,
                    component_sha256 TEXT NOT NULL,
                    state_json TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    PRIMARY KEY(relation_id,component_key)
                );
                CREATE INDEX IF NOT EXISTS idx_rel_committed_component_state
                    ON relational_committed_component_state(
                        relation_id,updated_at DESC
                    );

                CREATE TABLE IF NOT EXISTS relational_next_day_boot_checkpoints (
                    checkpoint_id TEXT PRIMARY KEY,
                    relation_id TEXT NOT NULL,
                    local_date TEXT NOT NULL,
                    prior_formal_eod_close_id TEXT NOT NULL,
                    prior_formal_eod_close_date TEXT NOT NULL,
                    formal_freeze_id TEXT NOT NULL,
                    formal_freeze_sha256 TEXT NOT NULL,
                    formal_snapshot_id TEXT NOT NULL,
                    formal_snapshot_sha256 TEXT NOT NULL,
                    prior_source_horizon_json TEXT NOT NULL,
                    required_boot_actions_json TEXT NOT NULL,
                    carry_forward_json TEXT NOT NULL,
                    open_cross_day_branches_json TEXT NOT NULL,
                    unresolved_items_json TEXT NOT NULL,
                    heads_json TEXT NOT NULL,
                    opening_instruction TEXT NOT NULL,
                    status TEXT NOT NULL,
                    checkpoint_sha256 TEXT NOT NULL,
                    consumed_run_id TEXT,
                    consumed_boot_receipt_id TEXT,
                    consumed_at TEXT,
                    boot_result_json TEXT,
                    created_at TEXT NOT NULL,
                    UNIQUE(relation_id,local_date)
                );
                CREATE INDEX IF NOT EXISTS idx_rel_next_day_checkpoint_runtime
                    ON relational_next_day_boot_checkpoints(
                        relation_id,local_date DESC
                    );

                CREATE TABLE IF NOT EXISTS relational_migration_runtime_checkpoints (
                    checkpoint_id TEXT PRIMARY KEY,
                    relation_id TEXT NOT NULL,
                    source_ref TEXT NOT NULL,
                    source_revision_id TEXT NOT NULL,
                    source_schema TEXT NOT NULL,
                    state_kind TEXT NOT NULL,
                    local_date TEXT NOT NULL,
                    legacy_run_id TEXT,
                    source_status TEXT NOT NULL,
                    source_horizon TEXT,
                    boot_receipt_ref TEXT,
                    writeback_receipt_ref TEXT,
                    verification_state TEXT NOT NULL,
                    usable_for_boot INTEGER NOT NULL,
                    feature_status_json TEXT NOT NULL,
                    head_lineage_json TEXT NOT NULL,
                    persistence_json TEXT NOT NULL,
                    verification_json TEXT NOT NULL,
                    metadata_json TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    UNIQUE(relation_id,source_ref,source_revision_id)
                );
                CREATE INDEX IF NOT EXISTS idx_rel_migration_runtime_checkpoint
                    ON relational_migration_runtime_checkpoints(
                        relation_id,usable_for_boot,local_date DESC,created_at DESC
                    );

                CREATE TABLE IF NOT EXISTS relational_temporal_samples (
                    sample_id TEXT PRIMARY KEY,
                    relation_id TEXT NOT NULL,
                    event_id TEXT,
                    channel TEXT,
                    context_regime TEXT NOT NULL,
                    sample_kind TEXT NOT NULL,
                    sample_seconds REAL,
                    eligible INTEGER NOT NULL,
                    exclusion_reason TEXT,
                    observed_at TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_rel_temporal_samples
                    ON relational_temporal_samples(
                        relation_id,channel,context_regime,sample_kind,observed_at
                    );

                CREATE TABLE IF NOT EXISTS relational_sent_reply_latency_samples (
                    sample_id TEXT PRIMARY KEY,
                    relation_id TEXT NOT NULL,
                    sent_event_id TEXT NOT NULL,
                    reply_event_id TEXT NOT NULL,
                    channel TEXT,
                    context_regime TEXT NOT NULL,
                    pairing_status TEXT NOT NULL,
                    pairing_basis TEXT NOT NULL,
                    sent_at TEXT NOT NULL,
                    reply_at TEXT NOT NULL,
                    gross_elapsed_seconds REAL NOT NULL,
                    latency_seconds REAL,
                    eligible INTEGER NOT NULL,
                    status TEXT NOT NULL,
                    exclusion_reason TEXT,
                    sent_source_tier TEXT NOT NULL,
                    reply_source_tier TEXT NOT NULL,
                    derived_source_tier TEXT NOT NULL,
                    source_use TEXT,
                    observed_at TEXT NOT NULL,
                    note TEXT NOT NULL,
                    metadata_json TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    UNIQUE(relation_id,sent_event_id,reply_event_id)
                );
                CREATE INDEX IF NOT EXISTS idx_rel_sent_reply_latency
                    ON relational_sent_reply_latency_samples(
                        relation_id,channel,context_regime,eligible,observed_at
                    );

                CREATE TABLE IF NOT EXISTS relational_seen_reply_latency_samples (
                    sample_id TEXT PRIMARY KEY,
                    relation_id TEXT NOT NULL,
                    sent_event_id TEXT NOT NULL,
                    reply_event_id TEXT NOT NULL,
                    channel TEXT,
                    context_regime TEXT NOT NULL,
                    seen_at TEXT NOT NULL,
                    seen_precision TEXT NOT NULL,
                    seen_by_json TEXT NOT NULL,
                    reply_at TEXT NOT NULL,
                    latency_seconds REAL NOT NULL,
                    status TEXT NOT NULL,
                    sent_source_tier TEXT NOT NULL,
                    reply_source_tier TEXT NOT NULL,
                    derived_source_tier TEXT NOT NULL,
                    source_use TEXT,
                    observed_at TEXT NOT NULL,
                    note TEXT NOT NULL,
                    metadata_json TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    UNIQUE(relation_id,sent_event_id,reply_event_id,seen_at)
                );
                CREATE INDEX IF NOT EXISTS idx_rel_seen_reply_latency
                    ON relational_seen_reply_latency_samples(
                        relation_id,channel,context_regime,observed_at
                    );

                CREATE TABLE IF NOT EXISTS relational_availability_boundaries (
                    boundary_id TEXT PRIMARY KEY,
                    relation_id TEXT NOT NULL,
                    subject_person_id TEXT NOT NULL,
                    evidence_event_id TEXT NOT NULL,
                    channel TEXT NOT NULL,
                    boundary_at TEXT NOT NULL,
                    availability_state TEXT NOT NULL,
                    boundary_kind TEXT NOT NULL,
                    source_use TEXT,
                    source_tier TEXT NOT NULL,
                    observed_at TEXT NOT NULL,
                    note TEXT NOT NULL,
                    metadata_json TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    UNIQUE(relation_id,evidence_event_id)
                );
                CREATE INDEX IF NOT EXISTS idx_rel_availability_boundaries
                    ON relational_availability_boundaries(
                        relation_id,subject_person_id,channel,boundary_at
                    );

                CREATE TABLE IF NOT EXISTS relational_availability_censoring (
                    assessment_id TEXT PRIMARY KEY,
                    relation_id TEXT NOT NULL,
                    subject_person_id TEXT NOT NULL,
                    channel TEXT NOT NULL,
                    context_regime TEXT NOT NULL,
                    interval_start TEXT NOT NULL,
                    interval_end TEXT NOT NULL,
                    knowledge_cutoff TEXT NOT NULL,
                    status TEXT NOT NULL,
                    censored INTEGER NOT NULL,
                    latency_eligible INTEGER NOT NULL,
                    effective_state_at_start TEXT NOT NULL,
                    censored_from TEXT,
                    reason TEXT NOT NULL,
                    boundary_ids_json TEXT NOT NULL,
                    censoring_boundary_ids_json TEXT NOT NULL,
                    boundary_fingerprint TEXT NOT NULL,
                    derived_source_tier TEXT NOT NULL,
                    metadata_json TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    UNIQUE(
                        relation_id,subject_person_id,channel,context_regime,
                        interval_start,interval_end,knowledge_cutoff,
                        boundary_fingerprint
                    )
                );
                CREATE INDEX IF NOT EXISTS idx_rel_availability_censoring
                    ON relational_availability_censoring(
                        relation_id,subject_person_id,channel,interval_start,
                        interval_end,created_at
                    );

                CREATE TABLE IF NOT EXISTS relational_sleep_windows (
                    sleep_window_id TEXT PRIMARY KEY,
                    relation_id TEXT NOT NULL,
                    subject_person_id TEXT NOT NULL,
                    channel TEXT NOT NULL,
                    start_boundary_id TEXT NOT NULL,
                    start_event_id TEXT NOT NULL,
                    sleep_start TEXT NOT NULL,
                    end_event_id TEXT NOT NULL,
                    sleep_end TEXT,
                    sleep_end_kind TEXT,
                    status TEXT NOT NULL,
                    start_source_tier TEXT NOT NULL,
                    end_source_tier TEXT,
                    derived_source_tier TEXT NOT NULL,
                    knowledge_available_at TEXT NOT NULL,
                    window_fingerprint TEXT NOT NULL UNIQUE,
                    note TEXT NOT NULL,
                    metadata_json TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_rel_sleep_windows
                    ON relational_sleep_windows(
                        relation_id,subject_person_id,channel,sleep_start,
                        knowledge_available_at
                    );

                CREATE TABLE IF NOT EXISTS relational_sleep_window_assessments (
                    assessment_id TEXT PRIMARY KEY,
                    relation_id TEXT NOT NULL,
                    subject_person_id TEXT NOT NULL,
                    pending_event_id TEXT NOT NULL,
                    channel TEXT NOT NULL,
                    interval_start TEXT NOT NULL,
                    observation_end TEXT NOT NULL,
                    knowledge_cutoff TEXT NOT NULL,
                    status TEXT NOT NULL,
                    sleep_context_known INTEGER NOT NULL,
                    gross_elapsed_latency_eligible INTEGER NOT NULL,
                    negative_nonresponse_eligible INTEGER NOT NULL,
                    branch_resolution_performed INTEGER NOT NULL,
                    overlap_start TEXT,
                    overlap_end TEXT,
                    reason TEXT NOT NULL,
                    sleep_window_ids_json TEXT NOT NULL,
                    window_fingerprint TEXT NOT NULL,
                    derived_source_tier TEXT NOT NULL,
                    metadata_json TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    UNIQUE(
                        relation_id,pending_event_id,observation_end,
                        knowledge_cutoff,window_fingerprint
                    )
                );
                CREATE INDEX IF NOT EXISTS idx_rel_sleep_window_assessments
                    ON relational_sleep_window_assessments(
                        relation_id,subject_person_id,pending_event_id,
                        observation_end,created_at
                    );


                CREATE TABLE IF NOT EXISTS relational_work_training_regimes (
                    regime_id TEXT PRIMARY KEY,
                    relation_id TEXT NOT NULL,
                    subject_person_id TEXT NOT NULL,
                    start_event_id TEXT NOT NULL,
                    regime_kind TEXT NOT NULL,
                    start_kind TEXT NOT NULL,
                    regime_start TEXT NOT NULL,
                    end_event_id TEXT NOT NULL,
                    regime_end TEXT,
                    end_kind TEXT,
                    status TEXT NOT NULL,
                    start_source_tier TEXT NOT NULL,
                    end_source_tier TEXT,
                    derived_source_tier TEXT NOT NULL,
                    knowledge_available_at TEXT NOT NULL,
                    regime_fingerprint TEXT NOT NULL UNIQUE,
                    note TEXT NOT NULL,
                    metadata_json TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_rel_work_training_regimes
                    ON relational_work_training_regimes(
                        relation_id,subject_person_id,regime_start,
                        knowledge_available_at
                    );

                CREATE TABLE IF NOT EXISTS relational_work_training_regime_assessments (
                    assessment_id TEXT PRIMARY KEY,
                    relation_id TEXT NOT NULL,
                    subject_person_id TEXT NOT NULL,
                    channel TEXT NOT NULL,
                    interval_start TEXT NOT NULL,
                    interval_end TEXT NOT NULL,
                    knowledge_cutoff TEXT NOT NULL,
                    status TEXT NOT NULL,
                    regime_context_known INTEGER NOT NULL,
                    context_regime TEXT NOT NULL,
                    cross_regime_latency_comparison_eligible INTEGER NOT NULL,
                    negative_nonresponse_from_timing_eligible INTEGER NOT NULL,
                    availability_censoring_performed INTEGER NOT NULL,
                    overlap_start TEXT,
                    overlap_end TEXT,
                    reason TEXT NOT NULL,
                    regime_ids_json TEXT NOT NULL,
                    regime_fingerprint TEXT NOT NULL,
                    derived_source_tier TEXT NOT NULL,
                    metadata_json TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    UNIQUE(
                        relation_id,subject_person_id,channel,
                        interval_start,interval_end,knowledge_cutoff,
                        regime_fingerprint
                    )
                );
                CREATE INDEX IF NOT EXISTS idx_rel_work_training_regime_assessments
                    ON relational_work_training_regime_assessments(
                        relation_id,subject_person_id,interval_start,
                        interval_end,created_at
                    );


                CREATE TABLE IF NOT EXISTS relational_travel_regimes (
                    regime_id TEXT PRIMARY KEY,
                    relation_id TEXT NOT NULL,
                    subject_person_id TEXT NOT NULL,
                    start_event_id TEXT NOT NULL,
                    travel_kind TEXT NOT NULL,
                    start_kind TEXT NOT NULL,
                    regime_start TEXT NOT NULL,
                    end_event_id TEXT NOT NULL,
                    regime_end TEXT,
                    end_kind TEXT,
                    status TEXT NOT NULL,
                    start_source_tier TEXT NOT NULL,
                    end_source_tier TEXT,
                    derived_source_tier TEXT NOT NULL,
                    knowledge_available_at TEXT NOT NULL,
                    regime_fingerprint TEXT NOT NULL UNIQUE,
                    note TEXT NOT NULL,
                    metadata_json TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_rel_travel_regimes
                    ON relational_travel_regimes(
                        relation_id,subject_person_id,regime_start,
                        knowledge_available_at
                    );

                CREATE TABLE IF NOT EXISTS relational_travel_regime_assessments (
                    assessment_id TEXT PRIMARY KEY,
                    relation_id TEXT NOT NULL,
                    subject_person_id TEXT NOT NULL,
                    channel TEXT NOT NULL,
                    interval_start TEXT NOT NULL,
                    interval_end TEXT NOT NULL,
                    knowledge_cutoff TEXT NOT NULL,
                    status TEXT NOT NULL,
                    regime_context_known INTEGER NOT NULL,
                    context_regime TEXT NOT NULL,
                    cross_regime_latency_comparison_eligible INTEGER NOT NULL,
                    negative_nonresponse_from_timing_eligible INTEGER NOT NULL,
                    availability_censoring_performed INTEGER NOT NULL,
                    overlap_start TEXT,
                    overlap_end TEXT,
                    reason TEXT NOT NULL,
                    regime_ids_json TEXT NOT NULL,
                    regime_fingerprint TEXT NOT NULL,
                    derived_source_tier TEXT NOT NULL,
                    metadata_json TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    UNIQUE(
                        relation_id,subject_person_id,channel,
                        interval_start,interval_end,knowledge_cutoff,
                        regime_fingerprint
                    )
                );
                CREATE INDEX IF NOT EXISTS idx_rel_travel_regime_assessments
                    ON relational_travel_regime_assessments(
                        relation_id,subject_person_id,interval_start,
                        interval_end,created_at
                    );


                CREATE TABLE IF NOT EXISTS relational_pending_branches (
                    branch_id TEXT PRIMARY KEY,
                    relation_id TEXT NOT NULL,
                    source_event_id TEXT NOT NULL,
                    branch_kind TEXT NOT NULL,
                    originator_person_id TEXT NOT NULL,
                    awaiting_person_id TEXT NOT NULL,
                    channel TEXT NOT NULL,
                    opened_at TEXT NOT NULL,
                    opened_available_to_engine_at TEXT NOT NULL,
                    opened_local_date TEXT NOT NULL,
                    status TEXT NOT NULL,
                    pending_basis TEXT NOT NULL,
                    resolution_condition_json TEXT NOT NULL,
                    source_tier TEXT NOT NULL,
                    branch_fingerprint TEXT NOT NULL UNIQUE,
                    note TEXT NOT NULL,
                    metadata_json TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_rel_pending_branches
                    ON relational_pending_branches(
                        relation_id,status,opened_local_date,opened_at
                    );

                CREATE TABLE IF NOT EXISTS relational_cross_day_branch_carries (
                    carry_id TEXT PRIMARY KEY,
                    relation_id TEXT NOT NULL,
                    branch_id TEXT NOT NULL,
                    close_date TEXT NOT NULL,
                    close_id TEXT NOT NULL,
                    source_horizon_sequence INTEGER NOT NULL,
                    knowledge_cutoff TEXT NOT NULL,
                    carried_to_date TEXT NOT NULL,
                    checkpoint_id TEXT NOT NULL,
                    status TEXT NOT NULL,
                    branch_fingerprint TEXT NOT NULL,
                    carry_fingerprint TEXT NOT NULL UNIQUE,
                    metadata_json TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    UNIQUE(branch_id,close_id)
                );
                CREATE INDEX IF NOT EXISTS idx_rel_cross_day_branch_carries
                    ON relational_cross_day_branch_carries(
                        relation_id,close_date,carried_to_date,branch_id
                    );


                CREATE TABLE IF NOT EXISTS relational_branch_resolutions (
                    resolution_id TEXT PRIMARY KEY,
                    relation_id TEXT NOT NULL,
                    branch_id TEXT NOT NULL UNIQUE,
                    source_event_id TEXT NOT NULL,
                    resolution_event_id TEXT NOT NULL,
                    resolution_kind TEXT NOT NULL,
                    resolved_at TEXT NOT NULL,
                    resolved_available_to_engine_at TEXT NOT NULL,
                    resolution_local_date TEXT NOT NULL,
                    prior_status TEXT NOT NULL,
                    final_status TEXT NOT NULL,
                    branch_source_tier TEXT NOT NULL,
                    resolution_source_tier TEXT NOT NULL,
                    derived_source_tier TEXT NOT NULL,
                    resolution_fingerprint TEXT NOT NULL UNIQUE,
                    note TEXT NOT NULL,
                    metadata_json TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_rel_branch_resolutions
                    ON relational_branch_resolutions(
                        relation_id,resolution_local_date,resolved_at,branch_id
                    );
                """
            )
            daily_columns = {
                str(row["name"])
                for row in c.execute(
                    "PRAGMA table_info(relational_daily_states)"
                ).fetchall()
            }
            if "prior_formal_eod_close_date" not in daily_columns:
                c.execute(
                    """
                    ALTER TABLE relational_daily_states
                    ADD COLUMN prior_formal_eod_close_date TEXT
                    """
                )
            if "prior_formal_eod_source_origin" not in daily_columns:
                c.execute(
                    """
                    ALTER TABLE relational_daily_states
                    ADD COLUMN prior_formal_eod_source_origin TEXT
                    """
                )

    def _load_boot_manifest(self) -> dict[str, Any]:
        path = self.boot_manifest_path
        try:
            raw = path.read_text(encoding="utf-8")
        except OSError as exc:
            raise RuntimeError(
                "MSC-RC-BOOT-MANIFEST-001: boot manifest is unavailable"
            ) from exc
        try:
            manifest = json.loads(raw)
        except json.JSONDecodeError as exc:
            raise RuntimeError(
                "MSC-RC-BOOT-MANIFEST-001: boot manifest is invalid JSON"
            ) from exc
        if not isinstance(manifest, dict):
            raise RuntimeError(
                "MSC-RC-BOOT-MANIFEST-001: boot manifest must be an object"
            )

        gate = manifest.get("preflight_gate")
        services = manifest.get("runtime_services")
        runtime_files = manifest.get("required_runtime_files")
        sequence = manifest.get("boot_sequence")
        if (
            manifest.get("schema") != BOOT_MANIFEST_SOURCE_SCHEMA
            or manifest.get("engine")
            != "Learning Thor Growth Engine V2.2"
            or manifest.get("invocation") != "Run Growth Engine V2."
            or manifest.get("mode") != "DETERMINISTIC_COLD_START"
            or manifest.get("timezone") != "America/Chicago"
            or not isinstance(gate, dict)
            or gate.get("required") is not True
            or gate.get("analytics_forbidden_before_boot_receipt")
            is not True
            or gate.get("boot_receipt_required") is not True
            or not str(gate.get("execution_plan") or "").strip()
            or not isinstance(services, list)
            or set(services) != BOOT_MANIFEST_REQUIRED_SERVICES
            or not isinstance(runtime_files, dict)
            or set(runtime_files) != BOOT_MANIFEST_REQUIRED_FILE_KEYS
            or any(
                not str(runtime_files.get(key) or "").strip()
                for key in BOOT_MANIFEST_REQUIRED_FILE_KEYS
            )
            or sequence != BOOT_MANIFEST_REQUIRED_SEQUENCE
            or not str(manifest.get("acceptance_rule") or "").strip()
        ):
            raise RuntimeError(
                "MSC-RC-BOOT-MANIFEST-001: boot manifest contract mismatch"
            )

        canonical = _json(manifest)
        return {
            "schema": BOOT_MANIFEST_SCHEMA,
            "owner": "BootLoader",
            "status": "PASS",
            "source_schema": BOOT_MANIFEST_SOURCE_SCHEMA,
            "source_path": str(path),
            "manifest_sha256": hashlib.sha256(
                canonical.encode("utf-8")
            ).hexdigest(),
            "source_file_sha256": hashlib.sha256(
                raw.encode("utf-8")
            ).hexdigest(),
            "engine": manifest["engine"],
            "invocation": manifest["invocation"],
            "mode": manifest["mode"],
            "timezone": manifest["timezone"],
            "preflight_gate": dict(gate),
            "runtime_services": list(services),
            "required_runtime_files": dict(runtime_files),
            "boot_sequence": list(sequence),
            "acceptance_rule": manifest["acceptance_rule"],
            "manifest": manifest,
            "execution_plan_reference": runtime_files[
                "execution_plan"
            ],
            "feature_registry_reference": runtime_files[
                "feature_registry"
            ],
            "execution_plan_loaded": False,
            "feature_registry_loaded": False,
            "required_dependencies_verified": False,
            "manifest_loader_executes_declared_sequence": False,
            "manifest_loader_mutates_analytic_state": False,
        }

    def _load_execution_plan(
        self,
        boot_manifest: dict[str, Any],
    ) -> dict[str, Any]:
        reference = str(
            (
                boot_manifest.get("required_runtime_files") or {}
            ).get("execution_plan")
            or ""
        ).strip()
        if reference != "Config/GE_Execution_Plan.json":
            raise RuntimeError(
                "MSC-RC-EXECUTION-PLAN-001: manifest execution-plan "
                "reference mismatch"
            )

        path = self.execution_plan_path
        try:
            raw = path.read_text(encoding="utf-8")
        except OSError as exc:
            raise RuntimeError(
                "MSC-RC-EXECUTION-PLAN-001: execution plan is unavailable"
            ) from exc
        source_bytes = raw.encode("utf-8")
        source_file_sha256 = hashlib.sha256(source_bytes).hexdigest()
        if (
            source_file_sha256 != EXECUTION_PLAN_SOURCE_SHA256
            or len(source_bytes) != EXECUTION_PLAN_SOURCE_BYTES
        ):
            raise RuntimeError(
                "MSC-RC-EXECUTION-PLAN-001: execution plan source hash mismatch"
            )
        try:
            plan = json.loads(raw)
        except json.JSONDecodeError as exc:
            raise RuntimeError(
                "MSC-RC-EXECUTION-PLAN-001: execution plan is invalid JSON"
            ) from exc
        if not isinstance(plan, dict):
            raise RuntimeError(
                "MSC-RC-EXECUTION-PLAN-001: execution plan must be an object"
            )

        hard_gate = plan.get("hard_gate")
        analytic_sequence = plan.get("analytic_sequence")
        post_commit_sequence = plan.get("post_commit_sequence")
        if (
            plan.get("schema") != EXECUTION_PLAN_SOURCE_SCHEMA
            or plan.get("date") != "2026-09-15"
            or plan.get("mode") != "RUNTIME_TEMPLATE"
            or not isinstance(hard_gate, dict)
            or hard_gate.get("name") != "PRE_ANALYTIC_BOOT_COMMIT"
            or hard_gate.get("analytics_blocked_until_pass") is not True
            or hard_gate.get("failure_behavior")
            != "STOP_BEFORE_ANALYTICS_AND_REPORT_FAIL"
            or hard_gate.get("required_steps")
            != EXECUTION_PLAN_HARD_GATE_STEPS
            or analytic_sequence != EXECUTION_PLAN_ANALYTIC_SEQUENCE
            or post_commit_sequence
            != EXECUTION_PLAN_POST_COMMIT_SEQUENCE
        ):
            raise RuntimeError(
                "MSC-RC-EXECUTION-PLAN-001: execution plan contract mismatch"
            )

        mapped_analytic = [
            EXECUTION_PLAN_NATIVE_STAGE_ALIASES.get(stage, stage)
            for stage in analytic_sequence
        ]
        hard_gate_positions = [
            PRE_ANALYTIC_STAGES.index(stage)
            for stage in EXECUTION_PLAN_HARD_GATE_STEPS
            if stage in PRE_ANALYTIC_STAGES
        ]
        if (
            len(hard_gate_positions)
            != len(EXECUTION_PLAN_HARD_GATE_STEPS)
            or hard_gate_positions != sorted(hard_gate_positions)
            or mapped_analytic != ANALYTIC_STAGES
            or post_commit_sequence != POST_COMMIT_STAGES
        ):
            raise RuntimeError(
                "MSC-RC-EXECUTION-PLAN-001: execution plan is not "
                "compatible with native runtime stages"
            )

        canonical = _json(plan)
        native_pre_analytic_extensions = [
            stage
            for stage in PRE_ANALYTIC_STAGES
            if stage not in EXECUTION_PLAN_HARD_GATE_STEPS
        ]
        return {
            "schema": EXECUTION_PLAN_SCHEMA,
            "owner": "BootLoader",
            "status": "PASS",
            "source_schema": EXECUTION_PLAN_SOURCE_SCHEMA,
            "source_reference": reference,
            "source_path": str(path),
            "source_file_sha256": source_file_sha256,
            "source_file_bytes": len(source_bytes),
            "recovered_source_sha256": EXECUTION_PLAN_SOURCE_SHA256,
            "recovered_source_bytes": EXECUTION_PLAN_SOURCE_BYTES,
            "plan_sha256": hashlib.sha256(
                canonical.encode("utf-8")
            ).hexdigest(),
            "template_date": plan["date"],
            "template_date_is_runtime_date": False,
            "mode": plan["mode"],
            "hard_gate": dict(hard_gate),
            "analytic_sequence": list(analytic_sequence),
            "post_commit_sequence": list(post_commit_sequence),
            "plan": plan,
            "hard_gate_step_count": len(
                EXECUTION_PLAN_HARD_GATE_STEPS
            ),
            "analytic_stage_count": len(
                EXECUTION_PLAN_ANALYTIC_SEQUENCE
            ),
            "post_commit_stage_count": len(
                EXECUTION_PLAN_POST_COMMIT_SEQUENCE
            ),
            "native_stage_aliases": dict(
                EXECUTION_PLAN_NATIVE_STAGE_ALIASES
            ),
            "native_pre_analytic_extensions":
                native_pre_analytic_extensions,
            "native_runtime_compatible": True,
            "plan_loaded": True,
            "plan_is_execution_authority": False,
            "analytics_gate_enforced_by_loader": False,
            "ordered_analytic_execution_performed_by_loader": False,
            "feature_registry_loaded": False,
            "features_dispatched": False,
        }

    def _load_feature_registry(
        self,
        boot_manifest: dict[str, Any],
    ) -> dict[str, Any]:
        reference = str(
            (
                boot_manifest.get("required_runtime_files") or {}
            ).get("feature_registry")
            or ""
        ).strip()
        if reference != "Config/GE_Feature_Registry.json":
            raise RuntimeError(
                "MSC-RC-FEATURE-REGISTRY-001: manifest feature-registry "
                "reference mismatch"
            )

        path = self.feature_registry_path
        try:
            raw = path.read_text(encoding="utf-8")
        except OSError as exc:
            raise RuntimeError(
                "MSC-RC-FEATURE-REGISTRY-001: feature registry is unavailable"
            ) from exc
        source_bytes = raw.encode("utf-8")
        source_file_sha256 = hashlib.sha256(source_bytes).hexdigest()
        if (
            source_file_sha256 != FEATURE_REGISTRY_SOURCE_SHA256
            or len(source_bytes) != FEATURE_REGISTRY_SOURCE_BYTES
        ):
            raise RuntimeError(
                "MSC-RC-FEATURE-REGISTRY-001: feature registry "
                "source hash/size mismatch"
            )
        try:
            registry = json.loads(raw)
        except json.JSONDecodeError as exc:
            raise RuntimeError(
                "MSC-RC-FEATURE-REGISTRY-001: feature registry is invalid JSON"
            ) from exc
        if not isinstance(registry, dict):
            raise RuntimeError(
                "MSC-RC-FEATURE-REGISTRY-001: feature registry must be an object"
            )

        policy = registry.get("policy")
        features = registry.get("features")
        if (
            registry.get("schema") != FEATURE_REGISTRY_SOURCE_SCHEMA
            or registry.get("status") != "ACTIVE"
            or not isinstance(policy, dict)
            or policy.get("enabled_feature_must_emit_status") is not True
            or policy.get("silent_feature_omission_forbidden") is not True
            or policy.get("allowed_no_data_statuses")
            != FEATURE_REGISTRY_ALLOWED_NO_DATA_STATUSES
            or policy.get("feature_output_is_not_independent_evidence")
            is not True
            or not isinstance(features, dict)
            or set(features) != set(FEATURE_REGISTRY)
        ):
            raise RuntimeError(
                "MSC-RC-FEATURE-REGISTRY-001: feature registry contract mismatch"
            )

        compatibility: dict[str, dict[str, Any]] = {}
        for key, source_spec in features.items():
            native_spec = FEATURE_REGISTRY.get(key)
            source_owner = str(source_spec.get("owner") or "")
            native_owner = FEATURE_REGISTRY_OWNER_ALIASES.get(source_owner)
            if (
                source_spec.get("enabled") is not True
                or native_spec is None
                or native_owner != native_spec.get("owner")
                or bool(source_spec.get("stateful"))
                != bool(native_spec.get("stateful"))
                or str(source_spec.get("dashboard_section") or "")
                != str(native_spec.get("dashboard_section") or "")
                or not str(source_spec.get("source_role") or "").strip()
            ):
                raise RuntimeError(
                    "MSC-RC-FEATURE-REGISTRY-001: feature registry "
                    f"native compatibility mismatch for {key}"
                )
            compatibility[key] = {
                "source_owner": source_owner,
                "native_owner": native_owner,
                "source_role": source_spec["source_role"],
                "stateful": bool(source_spec["stateful"]),
                "dashboard_section": source_spec["dashboard_section"],
                "guardrail": source_spec.get("guardrail"),
                "enabled": True,
            }

        canonical = _json(registry)
        return {
            "schema": FEATURE_REGISTRY_SCHEMA,
            "owner": "FeatureRuntimeManager",
            "status": "PASS",
            "source_schema": FEATURE_REGISTRY_SOURCE_SCHEMA,
            "source_reference": reference,
            "source_path": str(path),
            "source_file_sha256": source_file_sha256,
            "source_file_bytes": len(source_bytes),
            "recovered_source_sha256": FEATURE_REGISTRY_SOURCE_SHA256,
            "recovered_source_bytes": FEATURE_REGISTRY_SOURCE_BYTES,
            "registry_sha256": hashlib.sha256(
                canonical.encode("utf-8")
            ).hexdigest(),
            "registry_status": registry["status"],
            "policy": dict(policy),
            "features": dict(features),
            "registry": registry,
            "feature_count": len(features),
            "enabled_feature_count": sum(
                1 for spec in features.values()
                if spec.get("enabled") is True
            ),
            "enabled_feature_keys": [
                key
                for key, spec in features.items()
                if spec.get("enabled") is True
            ],
            "native_compatibility": compatibility,
            "native_runtime_compatible": True,
            "loaded_after_boot_receipt": True,
            "loaded_before_analytic_sequence": True,
            "registry_loaded": True,
            "registry_is_dispatch_authority": True,
            "dispatch_authority_stage": "DISPATCH_ENABLED_FEATURES",
            "features_dispatched_by_loader": False,
            "missing_data_status_emission_performed_by_loader": False,
        }

    @staticmethod
    def _no_data_status(
        *,
        status: str,
        required_value: str,
        available: bool,
        reason: str,
        scope: str,
        lifecycle_deferred: bool = False,
    ) -> dict[str, Any]:
        status = str(status or "").strip().upper()
        if status != "PASS" and status not in NO_DATA_ALLOWED_STATUSES:
            raise RuntimeError(
                "MSC-RC-NO-DATA-001: unsupported explicit status"
            )
        missing = bool(not available and not lifecycle_deferred)
        if missing and status not in NO_DATA_ALLOWED_STATUSES:
            raise RuntimeError(
                "MSC-RC-NO-DATA-001: unavailable value lacks explicit status"
            )
        return {
            "schema": NO_DATA_STATUS_SCHEMA,
            "source_schema": DASHBOARD_SOURCE_SCHEMA,
            "source_silent_omission_error":
                DASHBOARD_SOURCE_SILENT_OMISSION_ERROR,
            "scope": scope,
            "status": status,
            "required_value": required_value,
            "required_value_available": bool(available),
            "missing_data": missing,
            "explicit": bool(status != "PASS"),
            "lifecycle_deferred": bool(lifecycle_deferred),
            "reason": str(reason or "").strip(),
            "prose_only_substitution": False,
            "silent_omission": False,
        }

    def _feature_status_semantics(
        self,
        feature_key: str,
        status: str,
        output: dict[str, Any],
    ) -> dict[str, Any]:
        if status == "PASS":
            return self._no_data_status(
                status=status,
                required_value=feature_key,
                available=True,
                reason="required feature inputs were available",
                scope="feature",
            )
        if feature_key in {"DC_OBS10", "RC_NESTED_CONTROLLER_VIEW"}:
            available = output.get("latest_snapshot") is not None
            return self._no_data_status(
                status=status,
                required_value="master_wall_overlay",
                available=available,
                reason=(
                    "master wall snapshot unavailable"
                    if not available
                    else "feature emitted a non-PASS diagnostic status"
                ),
                scope="feature",
            )
        if feature_key == "LIVE_CALIBRATION_OVERLAY":
            unavailable = (
                status == "UNKNOWN"
                and "unavailable" in str(output.get("reason") or "")
            )
            return self._no_data_status(
                status=status,
                required_value="calibration_state_head",
                available=not unavailable,
                reason=str(
                    output.get("reason")
                    or (
                        "calibration overlay produced no current rows"
                        if status == "NO_OP"
                        else "calibration overlay status is partial"
                    )
                ),
                scope="feature",
            )
        if feature_key == "CONVERSATION_METER":
            available = output.get("meter_state") in {
                "EMPTY",
                "PARTIAL",
                "ACTIVE",
            }
            return self._no_data_status(
                status=status,
                required_value="current_day_event_register",
                available=available,
                reason=(
                    "current-day event register unavailable"
                    if not available
                    else (
                        "current day is OPEN/EMPTY"
                        if output.get("meter_status") == "OPEN_EMPTY"
                        else "conversation meter emitted explicit current-day state"
                    )
                ),
                scope="feature",
            )
        if feature_key == "TARGET_LANGUAGE_WORD_OF_DAY":
            available = output.get("evaluation_id") is not None
            return self._no_data_status(
                status=status,
                required_value="target_language_word_of_day_receipt",
                available=available,
                reason=(
                    "current-day target-language word receipt unavailable"
                    if not available
                    else (
                        "target-language source is mis-scoped"
                        if status == "PARTIAL"
                        else "target-language word receipt is available"
                    )
                ),
                scope="feature",
            )
        if feature_key == "LANGUAGE_RETENTION_CREDIT":
            available = output.get("evaluation_id") is not None
            return self._no_data_status(
                status=status,
                required_value="language_retention_credit_receipt",
                available=available,
                reason=(
                    "current-day demonstrated retention receipt unavailable"
                    if not available
                    else (
                        "retention source is partial or mis-scoped"
                        if status == "PARTIAL"
                        else "demonstrated retention receipt is available"
                    )
                ),
                scope="feature",
            )
        if feature_key == "VOCABULARY_WEEKLY_STATE":
            available = output.get("evaluation_id") is not None
            return self._no_data_status(
                status=status,
                required_value="vocabulary_weekly_state_receipt",
                available=available,
                reason=(
                    "weekly vocabulary state unavailable"
                    if not available
                    else (
                        "no target-language word is assigned for this week"
                        if status == "NO_OP"
                        else (
                            "weekly vocabulary state is partial or mis-scoped"
                            if status == "PARTIAL"
                            else "weekly vocabulary state is available"
                        )
                    )
                ),
                scope="feature",
            )
        if feature_key == "ETA_R_GIVEN_AFF":
            available = status != "UNKNOWN"
            return self._no_data_status(
                status=status,
                required_value="wall_snapshot_evidence",
                available=available,
                reason=(
                    "wall snapshot evidence unavailable"
                    if not available
                    else "observational metric is intentionally partial"
                ),
                scope="feature",
            )
        if feature_key == "WEEKLY_BAND_CONSOLIDATION":
            return self._no_data_status(
                status=status,
                required_value="weekly_goals_head",
                available=False,
                reason=str(
                    output.get("reason")
                    or "weekly goals state unavailable"
                ),
                scope="feature",
            )
        return self._no_data_status(
            status=status,
            required_value=feature_key,
            available=True,
            reason=str(
                output.get("reason")
                or "condition produced an explicit non-PASS result"
            ),
            scope="feature",
        )

    def _dashboard_status_semantics(
        self,
        *,
        section: str,
        status: str,
        payload: dict[str, Any],
    ) -> dict[str, Any]:
        if status == "PASS":
            return self._no_data_status(
                status=status,
                required_value=section,
                available=True,
                reason="required dashboard value is present",
                scope="dashboard",
            )
        if section == "RELATIONSHIP_WALL":
            available = payload.get("latest_snapshot") is not None
            return self._no_data_status(
                status=status,
                required_value="latest_snapshot",
                available=available,
                reason=(
                    "relationship wall snapshot unavailable"
                    if not available
                    else "relationship wall is not fully resolved"
                ),
                scope="dashboard",
            )
        if section == "FINAL_RUN_RECEIPT":
            return self._no_data_status(
                status=status,
                required_value="writeback_receipt_id",
                available=False,
                reason="final receipt is written after post-commit verification",
                scope="dashboard",
                lifecycle_deferred=True,
            )
        if "features" in payload:
            attached = payload.get("features") or []
            missing = [
                item
                for item in attached
                if (
                    item.get("output", {})
                    .get("missing_data_status", {})
                    .get("missing_data")
                    is True
                )
            ]
            return self._no_data_status(
                status=status,
                required_value=f"{section}.feature_outputs",
                available=not bool(missing),
                reason=(
                    "one or more feature inputs are unavailable"
                    if missing
                    else "feature section emitted an explicit non-PASS status"
                ),
                scope="dashboard",
            )
        return self._no_data_status(
            status=status,
            required_value=section,
            available=False,
            reason=str(
                payload.get("reason")
                or "required dashboard section has no complete native value"
            ),
            scope="dashboard",
        )

    def _no_data_report(
        self,
        *,
        feature_results: dict[str, Any],
        dashboard: dict[str, Any],
    ) -> dict[str, Any]:
        feature_entries = {
            key: value.get("output", {}).get("missing_data_status")
            for key, value in feature_results.items()
        }
        dashboard_entries = {
            key: value.get("payload", {}).get("missing_data_status")
            for key, value in dashboard.items()
            if key != "FINAL_RUN_RECEIPT"
        }
        feature_missing = sorted(
            key
            for key, value in feature_entries.items()
            if isinstance(value, dict)
            and value.get("missing_data") is True
        )
        dashboard_missing = sorted(
            key
            for key, value in dashboard_entries.items()
            if isinstance(value, dict)
            and value.get("missing_data") is True
        )
        return {
            "schema": NO_DATA_REPORT_SCHEMA,
            "owner": "MissingDataPolicy",
            "source_schema": DASHBOARD_SOURCE_SCHEMA,
            "source_silent_omission_error":
                DASHBOARD_SOURCE_SILENT_OMISSION_ERROR,
            "allowed_statuses": list(NO_DATA_ALLOWED_STATUSES),
            "every_dashboard_section_required": True,
            "prose_only_substitution_forbidden": True,
            "silent_omission_forbidden": True,
            "feature_entries": feature_entries,
            "dashboard_entries": dashboard_entries,
            "feature_missing_keys": feature_missing,
            "dashboard_missing_sections": dashboard_missing,
            "feature_missing_count": len(feature_missing),
            "dashboard_missing_count": len(dashboard_missing),
            "lifecycle_deferred_sections": ["FINAL_RUN_RECEIPT"],
            "explicit_status_emission_complete": True,
        }

    def _dispatch_enabled_features(
        self,
        *,
        run_id: str,
        feature_registry: dict[str, Any],
        relation_state: dict[str, Any],
        heads: dict[str, Any],
        source_horizon_stamp: dict[str, Any],
    ) -> tuple[dict[str, Any], dict[str, Any]]:
        enabled_keys = list(
            feature_registry.get("enabled_feature_keys") or []
        )
        source_features = feature_registry.get("features") or {}
        compatibility = (
            feature_registry.get("native_compatibility") or {}
        )
        base = {
            "schema": FEATURE_DISPATCH_SCHEMA,
            "owner": "FeatureRuntimeManager",
            "run_id": run_id,
            "registry_schema": feature_registry.get("schema"),
            "registry_source_schema": feature_registry.get(
                "source_schema"
            ),
            "registry_sha256": feature_registry.get("registry_sha256"),
            "enabled_feature_keys": enabled_keys,
            "enabled_feature_count": len(enabled_keys),
            "registry_is_dispatch_authority": True,
            "static_registry_used_as_dispatch_authority": False,
            "dispatch_occurs_at_analytic_stage": "DISPATCH_ENABLED_FEATURES",
            "missing_data_policy_applied_by_dispatch": True,
            "no_data_status_synthesized_by_dispatch": True,
            "silent_omission": False,
        }
        if (
            feature_registry.get("status") != "PASS"
            or feature_registry.get("native_runtime_compatible")
            is not True
            or not enabled_keys
            or set(enabled_keys)
            != {
                key
                for key, spec in source_features.items()
                if spec.get("enabled") is True
            }
        ):
            return {}, {
                **base,
                "status": "BLOCKED",
                "completed_feature_keys": [],
                "feature_statuses": {},
                "error_code": "MSC-RC-FEATURE-DISPATCH-001",
                "reason": "loaded feature registry is not dispatchable",
            }

        pending: dict[str, dict[str, Any]] = {}
        active_feature_key: str | None = None
        try:
            for key in enabled_keys:
                active_feature_key = key
                source_spec = source_features.get(key) or {}
                native_spec = compatibility.get(key) or {}
                if (
                    source_spec.get("enabled") is not True
                    or native_spec.get("enabled") is not True
                    or not str(native_spec.get("native_owner") or "")
                    or not str(
                        native_spec.get("dashboard_section") or ""
                    )
                ):
                    raise RuntimeError(
                        f"invalid loaded feature definition for {key}"
                    )
                status, output = self._feature_status(
                    key,
                    relation_state,
                    heads,
                )
                if status not in ALLOWED_STAGE_STATUSES:
                    raise RuntimeError(
                        f"feature {key} emitted invalid status {status}"
                    )
                output = (
                    dict(output)
                    if isinstance(output, dict)
                    else {"value": output}
                )
                output["missing_data_status"] = (
                    self._feature_status_semantics(
                        key,
                        status,
                        output,
                    )
                )
                output.update(
                    {
                        "source_horizon": source_horizon_stamp,
                        "feature_registry_sha256": feature_registry.get(
                            "registry_sha256"
                        ),
                        "feature_source_role": source_spec.get(
                            "source_role"
                        ),
                        "feature_source_owner": source_spec.get("owner"),
                        "feature_output_is_independent_evidence": False,
                    }
                )
                pending[key] = {
                    "status": status,
                    "output": output,
                    "owner": native_spec["native_owner"],
                    "source_owner": source_spec.get("owner"),
                    "source_role": source_spec.get("source_role"),
                    "stateful": bool(native_spec.get("stateful")),
                    "dashboard_section": native_spec[
                        "dashboard_section"
                    ],
                    "guardrail": source_spec.get("guardrail"),
                    "enabled": True,
                }
        except Exception as exc:
            reason = str(exc)
            if active_feature_key:
                reason = f"{active_feature_key}: {reason}"
            return {}, {
                **base,
                "status": "BLOCKED",
                "completed_feature_keys": [],
                "feature_statuses": {},
                "error_code": "MSC-RC-FEATURE-DISPATCH-001",
                "reason": reason,
            }

        if set(pending) != set(enabled_keys):
            return {}, {
                **base,
                "status": "BLOCKED",
                "completed_feature_keys": sorted(pending),
                "feature_statuses": {
                    key: value["status"]
                    for key, value in pending.items()
                },
                "error_code": "MSC-RC-FEATURE-DISPATCH-001",
                "reason": "enabled feature dispatch was incomplete",
            }

        with self.store.connect() as c:
            for key, value in pending.items():
                c.execute(
                    """
                    INSERT OR REPLACE INTO relational_feature_results(
                        run_id,feature_key,owner,status,output_json,
                        dashboard_section,created_at
                    ) VALUES(?,?,?,?,?,?,?)
                    """,
                    (
                        run_id,
                        key,
                        value["owner"],
                        value["status"],
                        _json(value["output"]),
                        value["dashboard_section"],
                        utcnow(),
                    ),
                )

        dispatch = {
            **base,
            "status": "PASS",
            "completed_feature_keys": list(enabled_keys),
            "completed_feature_count": len(pending),
            "feature_statuses": {
                key: value["status"]
                for key, value in pending.items()
            },
            "persisted_feature_keys": list(enabled_keys),
            "all_enabled_features_invoked": True,
            "all_enabled_features_persisted": True,
            "error_code": None,
            "reason": None,
        }
        return pending, dispatch

    def register_runtime_artifact(
        self,
        *,
        relation_id: str,
        artifact_key: str,
        version: str,
        semantic_schema: str,
        status: str,
        compatibility_marker: str,
        precedence: int,
        source_ref: str,
        as_of: str | None = None,
        required_for_boot: bool = False,
        metadata: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        self.store.get_relation(relation_id)
        artifact_key = str(artifact_key or "").strip().lower()
        version = str(version or "").strip()
        semantic_schema = str(semantic_schema or "").strip()
        status = str(status or "").strip().upper()
        compatibility_marker = str(
            compatibility_marker or ""
        ).strip().upper()
        source_ref = str(source_ref or "").strip()
        if not all(
            (
                artifact_key,
                version,
                semantic_schema,
                status,
                compatibility_marker,
                source_ref,
            )
        ):
            raise ValueError(
                "artifact identity/version/schema/status/marker/source are required"
            )
        if compatibility_marker not in {
            "COMPATIBLE",
            "INCOMPATIBLE",
            "UNKNOWN",
        }:
            raise ValueError(
                "compatibility_marker must be COMPATIBLE, INCOMPATIBLE, or UNKNOWN"
            )
        precedence_value = int(precedence)
        if precedence_value < 0:
            raise ValueError("artifact precedence must be >= 0")
        artifact_id = "rel-artifact-" + uuid.uuid4().hex
        registered_at = utcnow()
        with self.store.connect() as c:
            existing = c.execute(
                """
                SELECT * FROM relational_runtime_artifact_catalog
                WHERE relation_id=? AND artifact_key=?
                  AND version=? AND source_ref=?
                """,
                (
                    relation_id,
                    artifact_key,
                    version,
                    source_ref,
                ),
            ).fetchone()
            if existing is not None:
                item = self._runtime_artifact_item(existing)
                item["deduplicated"] = True
                return item
            c.execute(
                """
                INSERT INTO relational_runtime_artifact_catalog(
                    artifact_id,relation_id,artifact_key,version,
                    semantic_schema,status,compatibility_marker,
                    precedence,as_of,source_ref,required_for_boot,
                    metadata_json,registered_at
                ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)
                """,
                (
                    artifact_id,
                    relation_id,
                    artifact_key,
                    version,
                    semantic_schema,
                    status,
                    compatibility_marker,
                    precedence_value,
                    str(as_of or "").strip() or None,
                    source_ref,
                    int(bool(required_for_boot)),
                    _json(metadata or {}),
                    registered_at,
                ),
            )
            row = c.execute(
                """
                SELECT * FROM relational_runtime_artifact_catalog
                WHERE artifact_id=?
                """,
                (artifact_id,),
            ).fetchone()
        item = self._runtime_artifact_item(row)
        item["deduplicated"] = False
        return item

    @staticmethod
    def _runtime_artifact_item(row: Any) -> dict[str, Any]:
        item = dict(row)
        item["required_for_boot"] = bool(item["required_for_boot"])
        item["metadata"] = _decode(item.pop("metadata_json"), {})
        return item

    def _resolve_runtime_artifacts(
        self,
        relation_id: str,
        local_date: str,
    ) -> dict[str, Any]:
        with self.store.connect() as c:
            rows = c.execute(
                """
                SELECT * FROM relational_runtime_artifact_catalog
                WHERE relation_id=?
                ORDER BY artifact_key,precedence DESC,
                         COALESCE(as_of,'') DESC,version DESC,artifact_id
                """,
                (relation_id,),
            ).fetchall()

        by_key: dict[str, list[dict[str, Any]]] = {}
        for row in rows:
            item = self._runtime_artifact_item(row)
            by_key.setdefault(item["artifact_key"], []).append(item)

        accepted_statuses = {
            "COMPLETE",
            "PROMOTED",
            "CURRENT",
            "VALIDATED",
        }
        selected: dict[str, dict[str, Any]] = {}
        rejected: list[dict[str, Any]] = []
        blocking_keys: list[str] = []

        for artifact_key, candidates in by_key.items():
            eligible: list[dict[str, Any]] = []
            for candidate in candidates:
                if candidate["compatibility_marker"] != "COMPATIBLE":
                    rejected.append(
                        {
                            "artifact_key": artifact_key,
                            "artifact_id": candidate["artifact_id"],
                            "version": candidate["version"],
                            "reason": (
                                "INCOMPATIBLE"
                                if candidate["compatibility_marker"]
                                == "INCOMPATIBLE"
                                else "UNKNOWN_COMPATIBILITY"
                            ),
                        }
                    )
                    continue
                if candidate["status"] not in accepted_statuses:
                    rejected.append(
                        {
                            "artifact_key": artifact_key,
                            "artifact_id": candidate["artifact_id"],
                            "version": candidate["version"],
                            "reason": "UNPROMOTED_OR_STALE_STATUS",
                            "status": candidate["status"],
                        }
                    )
                    continue
                eligible.append(candidate)

            if eligible:
                winner = eligible[0]
                selected[artifact_key] = winner
                for stale in eligible[1:]:
                    rejected.append(
                        {
                            "artifact_key": artifact_key,
                            "artifact_id": stale["artifact_id"],
                            "version": stale["version"],
                            "reason": "STALE_VERSION",
                            "selected_artifact_id": winner[
                                "artifact_id"
                            ],
                            "selected_version": winner["version"],
                        }
                    )
            elif any(
                bool(candidate.get("required_for_boot"))
                for candidate in candidates
            ):
                blocking_keys.append(artifact_key)

        return {
            "schema": ARTIFACT_RESOLVER_SCHEMA,
            "owner": "ArtifactResolver",
            "relation_id": relation_id,
            "local_date": local_date,
            "candidate_count": len(rows),
            "artifact_keys": sorted(by_key),
            "selected": selected,
            "rejected": rejected,
            "blocking_keys": sorted(blocking_keys),
            "status": (
                "BLOCKED"
                if blocking_keys
                else ("PASS" if rows else "NO_OP")
            ),
            "selection_rule": (
                "compatible + COMPLETE/PROMOTED/CURRENT/VALIDATED; "
                "highest explicit precedence, then artifact as_of; "
                "filesystem mtime never selects runtime artifact"
            ),
            "filesystem_mtime_used": False,
            "registration_time_is_not_version_authority": True,
            "missing_required_artifact_falls_back_to_stale": False,
            "stale_runtime_pointer_rewritten": False,
            "stale_runtime_head_self_heal_performed": False,
        }

    def _resolve_day_rollover(
        self,
        relation_id: str,
        requested_local_date: str,
    ) -> dict[str, Any]:
        try:
            target_date = datetime.date.fromisoformat(
                str(requested_local_date or "").strip()
            )
        except ValueError as exc:
            raise ValueError(
                "MSC-RC-DAY-ROLLOVER-001: local_date must be ISO YYYY-MM-DD"
            ) from exc

        with self.store.connect() as c:
            persisted = c.execute(
                """
                SELECT local_date,latest_run_id,status
                FROM relational_runtime_heads
                WHERE relation_id=?
                """,
                (relation_id,),
            ).fetchone()

        active_date = None
        if persisted is not None:
            try:
                active_date = datetime.date.fromisoformat(
                    str(persisted["local_date"] or "")
                )
            except ValueError as exc:
                raise ValueError(
                    "MSC-RC-DAY-ROLLOVER-001: persisted runtime head "
                    "has invalid local_date"
                ) from exc

        if active_date is not None and target_date < active_date:
            raise ValueError(
                "MSC-RC-DAY-ROLLOVER-001: requested date precedes "
                "persisted runtime head"
            )

        if active_date is None:
            status = "INITIALIZE"
            rolled_over = False
            fresh_window = True
        elif target_date == active_date:
            status = "SAME_DAY"
            rolled_over = False
            fresh_window = False
        else:
            status = "ROLLOVER"
            rolled_over = True
            fresh_window = True

        return {
            "schema": DAY_ROLLOVER_SCHEMA,
            "owner": "DayRolloverManager",
            "status": status,
            "active_runtime_date_before": (
                active_date.isoformat() if active_date is not None else None
            ),
            "target_local_date": target_date.isoformat(),
            "rolled_over": rolled_over,
            "fresh_observation_window": fresh_window,
            "current_day_status": "OPEN",
            "prior_state_role": (
                "baseline_only" if active_date is not None else "none"
            ),
            "prior_day_evidence_backfilled": False,
            "unresolved_branches_preserved": True,
            "branch_state_mutated": False,
            "daily_state_materialization_deferred": False,
            "event_register_materialization_deferred": False,
            "analytics_may_start_before_boot_receipt": False,
            "source_error_code_if_pinned": "GE2-ROLLOVER-001",
            "native_error_code_if_invalid": "MSC-RC-DAY-ROLLOVER-001",
        }


    @staticmethod
    def _daily_state_item(row: Any) -> dict[str, Any]:
        item = dict(row)
        item["morning_telemetry"] = _decode(
            item.pop("morning_telemetry_json"),
            {},
        )
        item["objectives"] = _decode(item.pop("objectives_json"), [])
        item["observations"] = _decode(
            item.pop("observations_json"),
            [],
        )
        item["unknowns"] = _decode(item.pop("unknowns_json"), [])
        item["schema"] = DAILY_STATE_SCHEMA
        return item

    def _load_or_create_daily_state(
        self,
        relation_id: str,
        local_date: str,
        *,
        run_id: str,
        prior_formal_eod: dict[str, Any] | None,
    ) -> dict[str, Any]:
        with self.store.connect() as c:
            existing = c.execute(
                """
                SELECT * FROM relational_daily_states
                WHERE relation_id=? AND local_date=?
                """,
                (relation_id, local_date),
            ).fetchone()
            if existing is not None:
                item = self._daily_state_item(existing)
                if item["status"] not in {"OPEN", "CLOSED"}:
                    raise RuntimeError(
                        "MSC-RC-DAILY-STATE-001: invalid persisted status"
                    )
                item.update(
                    {
                        "created": False,
                        "loaded": True,
                        "fresh_observation_window": False,
                        "prior_baseline_rebound_on_load": False,
                        "prior_day_observations_copied": False,
                    }
                )
                return item

            daily_state_id = "rel-daily-state-" + uuid.uuid4().hex
            created_at = utcnow()
            prior_close_id = (
                str(prior_formal_eod.get("close_id") or "").strip()
                if isinstance(prior_formal_eod, dict)
                else ""
            ) or None
            prior_close_date = (
                str(prior_formal_eod.get("close_date") or "").strip()
                if isinstance(prior_formal_eod, dict)
                else ""
            ) or None
            prior_source_origin = (
                str(prior_formal_eod.get("source_origin") or "").strip()
                if isinstance(prior_formal_eod, dict)
                else ""
            ) or None
            c.execute(
                """
                INSERT INTO relational_daily_states(
                    daily_state_id,relation_id,local_date,status,
                    prior_formal_eod_close_id,
                    prior_formal_eod_close_date,
                    prior_formal_eod_source_origin,
                    morning_telemetry_json,objectives_json,
                    observations_json,unknowns_json,
                    created_by_run_id,created_at,updated_at
                ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                """,
                (
                    daily_state_id,
                    relation_id,
                    local_date,
                    "OPEN",
                    prior_close_id,
                    prior_close_date,
                    prior_source_origin,
                    _json({}),
                    _json([]),
                    _json([]),
                    _json([]),
                    run_id,
                    created_at,
                    created_at,
                ),
            )
            row = c.execute(
                """
                SELECT * FROM relational_daily_states
                WHERE daily_state_id=?
                """,
                (daily_state_id,),
            ).fetchone()

        item = self._daily_state_item(row)
        item.update(
            {
                "created": True,
                "loaded": False,
                "fresh_observation_window": True,
                "prior_baseline_rebound_on_load": False,
                "prior_day_observations_copied": False,
            }
        )
        return item

    @staticmethod
    def _event_register_item(row: Any) -> dict[str, Any]:
        item = dict(row)
        item["packet_index"] = _decode(item.pop("packet_index_json"), [])
        item["schema"] = EVENT_REGISTER_SCHEMA
        return item

    def _current_day_packet_index(
        self,
        relation_id: str,
        local_date: str,
        *,
        through_sequence: int,
    ) -> list[dict[str, Any]]:
        sequence = max(0, int(through_sequence or 0))
        with self.store.connect() as c:
            rows = c.execute(
                """
                SELECT event_id,ingest_sequence,event_time,
                       available_to_engine_at
                FROM evidence_events
                WHERE relation_id=? AND runtime_eligible=1
                  AND ingest_sequence<=?
                  AND substr(event_time,1,10)=?
                ORDER BY ingest_sequence
                """,
                (relation_id, sequence, local_date),
            ).fetchall()
        return [
            {
                "event_id": str(row["event_id"]),
                "ingest_sequence": int(row["ingest_sequence"]),
                "event_time": str(row["event_time"]),
                "available_to_engine_at": str(
                    row["available_to_engine_at"]
                ),
            }
            for row in rows
        ]

    def _load_or_create_event_register(
        self,
        relation_id: str,
        local_date: str,
        *,
        run_id: str,
        source_horizon_sequence: int,
        day_status: str,
    ) -> dict[str, Any]:
        if day_status not in {"OPEN", "CLOSED"}:
            raise RuntimeError(
                "MSC-RC-EVENT-REGISTER-001: invalid current-day status"
            )
        packet_index = self._current_day_packet_index(
            relation_id,
            local_date,
            through_sequence=source_horizon_sequence,
        )
        packet_cursor_sequence = max(
            [int(item["ingest_sequence"]) for item in packet_index],
            default=0,
        )

        with self.store.connect() as c:
            existing = c.execute(
                """
                SELECT * FROM relational_current_day_event_registers
                WHERE relation_id=? AND local_date=?
                """,
                (relation_id, local_date),
            ).fetchone()
            if existing is not None:
                item = self._event_register_item(existing)
                if item["status"] not in {"OPEN", "CLOSED"}:
                    raise RuntimeError(
                        "MSC-RC-EVENT-REGISTER-001: "
                        "invalid persisted status"
                    )
                synchronized_to_closed_day = False
                if item["status"] != day_status:
                    if item["status"] == "OPEN" and day_status == "CLOSED":
                        c.execute(
                            """
                            UPDATE relational_current_day_event_registers
                            SET status='CLOSED',updated_at=?
                            WHERE event_register_id=?
                            """,
                            (utcnow(), item["event_register_id"]),
                        )
                        existing = c.execute(
                            """
                            SELECT *
                            FROM relational_current_day_event_registers
                            WHERE event_register_id=?
                            """,
                            (item["event_register_id"],),
                        ).fetchone()
                        item = self._event_register_item(existing)
                        synchronized_to_closed_day = True
                    else:
                        raise RuntimeError(
                            "MSC-RC-EVENT-REGISTER-001: "
                            "daily-state/register status disagreement"
                        )
                refreshed = False
                if item["status"] == "OPEN":
                    persisted_cursor = int(
                        item.get("packet_cursor_sequence") or 0
                    )
                    if packet_cursor_sequence < persisted_cursor:
                        raise RuntimeError(
                            "MSC-RC-EVENT-REGISTER-001: "
                            "packet cursor regressed"
                        )
                    if (
                        packet_cursor_sequence != persisted_cursor
                        or item.get("packet_index") != packet_index
                    ):
                        c.execute(
                            """
                            UPDATE relational_current_day_event_registers
                            SET packet_cursor_sequence=?,
                                packet_index_json=?,updated_at=?
                            WHERE event_register_id=?
                            """,
                            (
                                packet_cursor_sequence,
                                _json(packet_index),
                                utcnow(),
                                item["event_register_id"],
                            ),
                        )
                        refreshed = True
                        existing = c.execute(
                            """
                            SELECT *
                            FROM relational_current_day_event_registers
                            WHERE event_register_id=?
                            """,
                            (item["event_register_id"],),
                        ).fetchone()
                        item = self._event_register_item(existing)
                if int(item["processed_horizon_sequence"] or 0) > int(
                    item["packet_cursor_sequence"] or 0
                ):
                    raise RuntimeError(
                        "MSC-RC-EVENT-REGISTER-001: "
                        "processed horizon exceeds packet cursor"
                    )
                item.update(
                    {
                        "created": False,
                        "loaded": True,
                        "refreshed_from_event_store": refreshed,
                        "prior_day_packets_copied": False,
                        "processed_horizon_advanced_on_load": False,
                        "synchronized_to_closed_day":
                            synchronized_to_closed_day,
                    }
                )
                return item

            event_register_id = "rel-event-register-" + uuid.uuid4().hex
            created_at = utcnow()
            c.execute(
                """
                INSERT INTO relational_current_day_event_registers(
                    event_register_id,relation_id,local_date,status,
                    packet_cursor_sequence,processed_horizon_sequence,
                    packet_index_json,created_by_run_id,created_at,updated_at
                ) VALUES(?,?,?,?,?,?,?,?,?,?)
                """,
                (
                    event_register_id,
                    relation_id,
                    local_date,
                    day_status,
                    packet_cursor_sequence,
                    0,
                    _json(packet_index),
                    run_id,
                    created_at,
                    created_at,
                ),
            )
            row = c.execute(
                """
                SELECT * FROM relational_current_day_event_registers
                WHERE event_register_id=?
                """,
                (event_register_id,),
            ).fetchone()

        item = self._event_register_item(row)
        item.update(
            {
                "created": True,
                "loaded": False,
                "refreshed_from_event_store": False,
                "prior_day_packets_copied": False,
                "processed_horizon_advanced_on_load": False,
            }
        )
        return item


    def register_migration_checkpoint(
        self,
        *,
        relation_id: str,
        source_ref: str,
        source_revision_id: str,
        source_schema: str,
        state_kind: str,
        local_date: str,
        legacy_run_id: str | None,
        source_status: str,
        source_horizon: str | None,
        receipt_refs: dict[str, Any],
        feature_status: list[dict[str, Any]],
        head_lineage: dict[str, Any],
        persistence: dict[str, Any],
        verification_state: str,
        verification: dict[str, Any],
        usable_for_boot: bool,
        metadata: dict[str, Any] | None = None,
        actor: str = "owner",
    ) -> dict[str, Any]:
        self.store.get_relation(relation_id)
        if state_kind not in {"runtime_state", "writeback_state"}:
            raise ValueError("unsupported migration runtime checkpoint kind")
        if verification_state not in {"VERIFIED", "FAILED", "UNVERIFIED"}:
            raise ValueError("unsupported migration checkpoint verification state")
        source_ref = str(source_ref or "").strip()
        source_revision_id = str(source_revision_id or "").strip().lower()
        source_schema = str(source_schema or "").strip()
        local_date = str(local_date or "").strip()
        if (
            not source_ref
            or len(source_revision_id) != 64
            or not source_schema
            or not local_date
        ):
            raise ValueError(
                "migration runtime checkpoint requires source identity/schema/date"
            )
        if not isinstance(receipt_refs, dict):
            raise ValueError("receipt_refs must be an object")
        if not isinstance(feature_status, list):
            raise ValueError("feature_status must be a list")
        if not isinstance(head_lineage, dict):
            raise ValueError("head_lineage must be an object")
        if not isinstance(persistence, dict):
            raise ValueError("persistence must be an object")
        if not isinstance(verification, dict):
            raise ValueError("verification must be an object")

        with self.store.connect() as c:
            existing = c.execute(
                """
                SELECT * FROM relational_migration_runtime_checkpoints
                WHERE relation_id=? AND source_ref=? AND source_revision_id=?
                """,
                (relation_id, source_ref, source_revision_id),
            ).fetchone()
            if existing is None:
                checkpoint_id = "rel-migration-runtime-" + uuid.uuid4().hex
                created_at = utcnow()
                c.execute(
                    """
                    INSERT INTO relational_migration_runtime_checkpoints(
                        checkpoint_id,relation_id,source_ref,source_revision_id,
                        source_schema,state_kind,local_date,legacy_run_id,
                        source_status,source_horizon,boot_receipt_ref,
                        writeback_receipt_ref,verification_state,usable_for_boot,
                        feature_status_json,head_lineage_json,persistence_json,
                        verification_json,metadata_json,created_at
                    ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                    """,
                    (
                        checkpoint_id,
                        relation_id,
                        source_ref[:1600],
                        source_revision_id,
                        source_schema[:180],
                        state_kind,
                        local_date[:120],
                        str(legacy_run_id or "")[:500] or None,
                        str(source_status or "UNKNOWN")[:80],
                        str(source_horizon or "")[:500] or None,
                        str(receipt_refs.get("boot") or "")[:1000] or None,
                        str(receipt_refs.get("writeback") or "")[:1000] or None,
                        verification_state,
                        1 if usable_for_boot else 0,
                        _json(feature_status),
                        _json(head_lineage),
                        _json(persistence),
                        _json(verification),
                        _json(metadata or {}),
                        created_at,
                    ),
                )
                self.store._audit(
                    c,
                    relation_id,
                    "MIGRATION_RUNTIME_CHECKPOINT_RECORDED",
                    "migration_runtime_checkpoint",
                    checkpoint_id,
                    actor=actor,
                    payload={
                        "source_schema": source_schema,
                        "state_kind": state_kind,
                        "local_date": local_date,
                        "verification_state": verification_state,
                        "usable_for_boot": bool(usable_for_boot),
                        "native_runtime_run_created": False,
                    },
                )
                row = c.execute(
                    """
                    SELECT * FROM relational_migration_runtime_checkpoints
                    WHERE checkpoint_id=?
                    """,
                    (checkpoint_id,),
                ).fetchone()
                deduplicated = False
            else:
                row = existing
                deduplicated = True
        item = self._migration_checkpoint_row(row)
        item["deduplicated"] = deduplicated
        return item

    @staticmethod
    def _next_day_checkpoint_row(row: Any) -> dict[str, Any]:
        item = dict(row)
        for key in (
            "prior_source_horizon_json",
            "required_boot_actions_json",
            "carry_forward_json",
            "open_cross_day_branches_json",
            "unresolved_items_json",
            "heads_json",
            "boot_result_json",
        ):
            item[key[:-5]] = _decode(item.pop(key), None)
        item["schema"] = NEXT_DAY_BOOT_CHECKPOINT_SCHEMA
        item["owner"] = "CheckpointBuilder"
        item["date"] = item["local_date"]
        return item

    @staticmethod
    def _next_day_checkpoint_hash_core(
        checkpoint: dict[str, Any],
    ) -> dict[str, Any]:
        return {
            "schema": NEXT_DAY_BOOT_CHECKPOINT_SCHEMA,
            "owner": "CheckpointBuilder",
            "checkpoint_id": checkpoint["checkpoint_id"],
            "relation_id": checkpoint["relation_id"],
            "local_date": checkpoint["local_date"],
            "date": checkpoint["local_date"],
            "prior_formal_eod_close_id":
                checkpoint["prior_formal_eod_close_id"],
            "prior_formal_eod_close_date":
                checkpoint["prior_formal_eod_close_date"],
            "formal_freeze_id":
                checkpoint["formal_freeze_id"],
            "formal_freeze_sha256":
                checkpoint["formal_freeze_sha256"],
            "formal_snapshot_id":
                checkpoint["formal_snapshot_id"],
            "formal_snapshot_sha256":
                checkpoint["formal_snapshot_sha256"],
            "prior_source_horizon":
                checkpoint["prior_source_horizon"],
            "required_boot_actions":
                checkpoint["required_boot_actions"],
            "carry_forward": checkpoint["carry_forward"],
            "open_cross_day_branches":
                checkpoint["open_cross_day_branches"],
            "unresolved_items":
                checkpoint["unresolved_items"],
            "heads": checkpoint["heads"],
            "opening_instruction":
                checkpoint["opening_instruction"],
            "status": "READY",
        }

    def _consume_next_day_boot_checkpoint(
        self,
        *,
        relation_id: str,
        local_date: str,
        run_id: str,
        boot_receipt_id: str,
        heads: dict[str, Any],
        daily_state: dict[str, Any],
        event_register: dict[str, Any],
    ) -> dict[str, Any]:
        with self.store.connect() as c:
            row = c.execute(
                """
                SELECT * FROM relational_next_day_boot_checkpoints
                WHERE relation_id=? AND local_date=?
                """,
                (relation_id, local_date),
            ).fetchone()
        if row is None:
            return {
                "schema": NEXT_DAY_BOOT_CHECKPOINT_SCHEMA,
                "owner": "CheckpointBuilder",
                "status": "NO_OP",
                "reason":
                    "no native next-day checkpoint for local date",
                "checkpoint_required": False,
                "checkpoint_consumed_this_run": False,
            }

        checkpoint = self._next_day_checkpoint_row(row)
        expected_hash = hashlib.sha256(
            _json(
                self._next_day_checkpoint_hash_core(
                    checkpoint
                )
            ).encode("utf-8")
        ).hexdigest()

        with self.store.connect() as c:
            freeze = c.execute(
                """
                SELECT * FROM relational_formal_eod_freezes
                WHERE freeze_id=? AND relation_id=?
                """,
                (
                    checkpoint["formal_freeze_id"],
                    relation_id,
                ),
            ).fetchone()
            close_row = c.execute(
                """
                SELECT close_id,close_date,snapshot_id,frozen
                FROM eod_closes
                WHERE close_id=? AND relation_id=?
                """,
                (
                    checkpoint[
                        "prior_formal_eod_close_id"
                    ],
                    relation_id,
                ),
            ).fetchone()

        prior_resolution = (
            heads.get("prior_formal_eod_resolution") or {}
        )
        canonical_heads = (
            heads.get("canonical_heads") or {}
        ).get("heads") or {}
        formal_head = (
            canonical_heads.get("formal_eod") or {}
        )
        timeline_head = (
            canonical_heads.get("current_timeline") or {}
        )
        live_wall_head = (
            canonical_heads.get("current_live_wall") or {}
        )
        weekly_goal_head = (
            canonical_heads.get("weekly_goal") or {}
        )
        calibration_head = (
            canonical_heads.get("calibration") or {}
        )
        carry = checkpoint.get("carry_forward") or {}

        checks = {
            "checkpoint_hash_matches": (
                checkpoint["checkpoint_sha256"]
                == expected_hash
            ),
            "checkpoint_boot_usable": (
                checkpoint["status"]
                in {"READY", "CONSUMED_PASS"}
            ),
            "target_local_date_matches": (
                checkpoint["local_date"] == local_date
            ),
            "prior_close_precedes_target_date": (
                checkpoint["prior_formal_eod_close_date"]
                < local_date
            ),
            "formal_freeze_matches": (
                freeze is not None
                and str(freeze["status"]) == "FROZEN"
                and str(freeze["freeze_sha256"])
                == checkpoint["formal_freeze_sha256"]
                and str(freeze["snapshot_id"])
                == checkpoint["formal_snapshot_id"]
                and str(freeze["snapshot_sha256"])
                == checkpoint["formal_snapshot_sha256"]
            ),
            "prior_formal_close_matches": (
                close_row is not None
                and str(close_row["close_id"])
                == checkpoint[
                    "prior_formal_eod_close_id"
                ]
                and str(close_row["close_date"])
                == checkpoint[
                    "prior_formal_eod_close_date"
                ]
                and str(close_row["snapshot_id"])
                == checkpoint["formal_snapshot_id"]
                and bool(close_row["frozen"])
            ),
            "runtime_prior_resolution_matches_checkpoint": (
                prior_resolution.get("status") == "RESOLVED"
                and prior_resolution.get(
                    "selected_close_id"
                )
                == checkpoint[
                    "prior_formal_eod_close_id"
                ]
                and prior_resolution.get(
                    "selected_close_date"
                )
                == checkpoint[
                    "prior_formal_eod_close_date"
                ]
            ),
            "formal_head_matches_checkpoint": (
                formal_head.get("status") == "RESOLVED"
                and formal_head.get("head_id")
                == checkpoint[
                    "prior_formal_eod_close_id"
                ]
            ),
            "daily_state_initialized_from_prior_close": (
                daily_state.get("local_date") == local_date
                and daily_state.get(
                    "prior_formal_eod_close_id"
                )
                == checkpoint[
                    "prior_formal_eod_close_id"
                ]
            ),
            "event_register_initialized_for_target_day": (
                event_register.get("local_date") == local_date
            ),
            "timeline_head_explicit": (
                timeline_head.get("status")
                in {"RESOLVED", "NO_HEAD"}
            ),
            "live_wall_head_explicit": (
                live_wall_head.get("status")
                in {"RESOLVED", "NO_HEAD"}
            ),
            "weekly_goal_head_explicit": (
                weekly_goal_head.get("status")
                in {"RESOLVED", "NO_HEAD"}
            ),
            "calibration_head_explicit": (
                calibration_head.get("status")
                in {"RESOLVED", "NO_HEAD"}
            ),
            "prior_day_observations_not_copied": (
                carry.get(
                    "prior_day_observations_copied"
                )
                is False
                and daily_state.get(
                    "prior_day_observations_copied"
                )
                is False
            ),
            "frozen_prior_day_not_reopened": (
                carry.get("frozen_prior_day_reopened")
                is False
            ),
            "late_prior_day_noncontact_not_invented": (
                carry.get(
                    "late_prior_day_noncontact_invented"
                )
                is False
            ),
        }
        failures = [
            key for key, value in checks.items()
            if not value
        ]
        if failures:
            return {
                "schema": NEXT_DAY_BOOT_CHECKPOINT_SCHEMA,
                "owner": "CheckpointBuilder",
                "status": "BLOCKED",
                "error_code":
                    NEXT_DAY_BOOT_CHECKPOINT_ERROR,
                "checkpoint_id":
                    checkpoint["checkpoint_id"],
                "checks": checks,
                "failures": failures,
                "checkpoint_consumed_this_run": False,
            }

        if checkpoint["status"] == "CONSUMED_PASS":
            prior_result = (
                checkpoint.get("boot_result") or {}
            )
            return {
                **prior_result,
                "schema": NEXT_DAY_BOOT_CHECKPOINT_SCHEMA,
                "owner": "CheckpointBuilder",
                "status": "PASS",
                "checkpoint_id":
                    checkpoint["checkpoint_id"],
                "checkpoint_sha256":
                    checkpoint["checkpoint_sha256"],
                "checkpoint_consumed_this_run": False,
                "checkpoint_already_consumed": True,
                "original_consumed_run_id":
                    checkpoint["consumed_run_id"],
                "original_consumed_boot_receipt_id":
                    checkpoint[
                        "consumed_boot_receipt_id"
                    ],
            }

        initialized = {
            "runtime_run_id": run_id,
            "boot_receipt_id": boot_receipt_id,
            "daily_state_id":
                daily_state.get("daily_state_id"),
            "event_register_id":
                event_register.get("event_register_id"),
            "formal_eod_close_id":
                checkpoint[
                    "prior_formal_eod_close_id"
                ],
            "current_timeline_head_id":
                timeline_head.get("head_id"),
            "current_live_wall_head_id":
                live_wall_head.get("head_id"),
            "weekly_goal_head_id":
                weekly_goal_head.get("head_id"),
            "calibration_head_id":
                calibration_head.get("head_id"),
        }
        boot_result = {
            "schema": NEXT_DAY_BOOT_CHECKPOINT_SCHEMA,
            "owner": "CheckpointBuilder",
            "status": "PASS",
            "checkpoint_id": checkpoint["checkpoint_id"],
            "checkpoint_sha256":
                checkpoint["checkpoint_sha256"],
            "prior_formal_eod": {
                "date":
                    checkpoint[
                        "prior_formal_eod_close_date"
                    ],
                "close_id":
                    checkpoint[
                        "prior_formal_eod_close_id"
                    ],
                "source_horizon":
                    checkpoint["prior_source_horizon"],
                "freeze_id":
                    checkpoint["formal_freeze_id"],
                "freeze_sha256":
                    checkpoint["formal_freeze_sha256"],
                "snapshot_id":
                    checkpoint["formal_snapshot_id"],
                "snapshot_sha256":
                    checkpoint["formal_snapshot_sha256"],
            },
            "required_boot_actions":
                checkpoint["required_boot_actions"],
            "checks": checks,
            "failures": [],
            "open_cross_day_branches":
                checkpoint["open_cross_day_branches"],
            "unresolved_items":
                checkpoint["unresolved_items"],
            "carry_forward": checkpoint["carry_forward"],
            "opening_instruction":
                checkpoint["opening_instruction"],
            "initialized": initialized,
            "checkpoint_consumed_this_run": True,
            "checkpoint_already_consumed": False,
            "late_prior_day_noncontact_invented": False,
            "frozen_prior_day_reopened": False,
        }
        consumed_at = utcnow()
        with self.store.connect() as c:
            c.execute(
                """
                UPDATE relational_next_day_boot_checkpoints
                SET status='CONSUMED_PASS',
                    consumed_run_id=?,
                    consumed_boot_receipt_id=?,
                    consumed_at=?,
                    boot_result_json=?
                WHERE checkpoint_id=? AND relation_id=?
                  AND status='READY'
                """,
                (
                    run_id,
                    boot_receipt_id,
                    consumed_at,
                    _json(boot_result),
                    checkpoint["checkpoint_id"],
                    relation_id,
                ),
            )
            if c.execute(
                "SELECT changes()"
            ).fetchone()[0] != 1:
                return {
                    "schema":
                        NEXT_DAY_BOOT_CHECKPOINT_SCHEMA,
                    "owner": "CheckpointBuilder",
                    "status": "BLOCKED",
                    "error_code":
                        NEXT_DAY_BOOT_CHECKPOINT_ERROR,
                    "checkpoint_id":
                        checkpoint["checkpoint_id"],
                    "checks": checks,
                    "failures": [
                        "checkpoint_consumption_compare_and_set_failed"
                    ],
                    "checkpoint_consumed_this_run": False,
                }
            c.execute(
                """
                UPDATE relational_day_checkpoints
                SET status='CONSUMED_PASS',consumed_at=?
                WHERE checkpoint_id=? AND relation_id=?
                """,
                (
                    consumed_at,
                    checkpoint["checkpoint_id"],
                    relation_id,
                ),
            )
            self.store._audit(
                c,
                relation_id,
                "NEXT_DAY_BOOT_CHECKPOINT_CONSUMED",
                "next_day_boot_checkpoint",
                checkpoint["checkpoint_id"],
                actor="runtime",
                payload={
                    "local_date": local_date,
                    "run_id": run_id,
                    "boot_receipt_id": boot_receipt_id,
                    "prior_formal_eod_close_id":
                        checkpoint[
                            "prior_formal_eod_close_id"
                        ],
                    "open_cross_day_branch_count":
                        len(
                            checkpoint[
                                "open_cross_day_branches"
                            ]
                            or []
                        ),
                },
            )
        boot_result["consumed_at"] = consumed_at
        return boot_result

    @staticmethod
    def _migration_checkpoint_row(row: Any) -> dict[str, Any]:
        item = dict(row)
        item["usable_for_boot"] = bool(item["usable_for_boot"])
        item["feature_status"] = _decode(
            item.pop("feature_status_json"),
            [],
        )
        item["head_lineage"] = _decode(item.pop("head_lineage_json"), {})
        item["persistence"] = _decode(item.pop("persistence_json"), {})
        item["verification"] = _decode(item.pop("verification_json"), {})
        item["metadata"] = _decode(item.pop("metadata_json"), {})
        return item

    def latest_migration_checkpoint(
        self,
        relation_id: str,
        *,
        usable_only: bool = True,
    ) -> dict[str, Any] | None:
        where = "relation_id=?"
        args: list[Any] = [relation_id]
        if usable_only:
            where += " AND usable_for_boot=1"
        with self.store.connect() as c:
            row = c.execute(
                f"""
                SELECT * FROM relational_migration_runtime_checkpoints
                WHERE {where}
                ORDER BY local_date DESC,created_at DESC
                LIMIT 1
                """,
                tuple(args),
            ).fetchone()
        return self._migration_checkpoint_row(row) if row is not None else None

    def migration_checkpoint_state(
        self,
        relation_id: str,
        *,
        limit: int = 100,
    ) -> dict[str, Any]:
        self.store.get_relation(relation_id)
        limit = max(1, min(500, int(limit)))
        with self.store.connect() as c:
            rows = c.execute(
                """
                SELECT * FROM relational_migration_runtime_checkpoints
                WHERE relation_id=?
                ORDER BY local_date DESC,created_at DESC
                LIMIT ?
                """,
                (relation_id, limit),
            ).fetchall()
        checkpoints = [self._migration_checkpoint_row(row) for row in rows]
        return {
            "ok": True,
            "schema": "MSC-RELATIONAL-MIGRATION-RUNTIME-CHECKPOINTS-1.0",
            "relation_id": relation_id,
            "summary": {
                "checkpoints": len(checkpoints),
                "usable_for_boot": sum(
                    1 for item in checkpoints if item["usable_for_boot"]
                ),
                "verified": sum(
                    1
                    for item in checkpoints
                    if item["verification_state"] == "VERIFIED"
                ),
            },
            "checkpoints": checkpoints,
        }

    def _record_stage(
        self,
        run_id: str,
        phase: str,
        ordinal: int,
        stage: str,
        status: str,
        detail: dict[str, Any] | None = None,
    ) -> StageResult:
        if status not in ALLOWED_STAGE_STATUSES:
            raise ValueError(f"unsupported stage status: {status}")
        detail = detail or {}
        with self.store.connect() as c:
            c.execute(
                """
                INSERT OR REPLACE INTO relational_stage_results(
                    run_id,phase,ordinal,stage,status,detail_json,created_at
                ) VALUES(?,?,?,?,?,?,?)
                """,
                (run_id, phase, ordinal, stage, status, _json(detail), utcnow()),
            )
        return StageResult(stage, status, detail)


    def _source_horizon_stamp(
        self,
        relation_id: str,
        through_sequence: int,
    ) -> dict[str, Any]:
        """Freeze the runtime-visible evidence horizon for one run."""
        sequence = max(0, int(through_sequence or 0))
        args = (relation_id, sequence)
        with self.store.connect() as c:
            count = int(
                c.execute(
                    """
                    SELECT COUNT(*)
                    FROM evidence_events
                    WHERE relation_id=? AND runtime_eligible=1
                      AND ingest_sequence<=?
                    """,
                    args,
                ).fetchone()[0]
            )
            latest = c.execute(
                """
                SELECT event_id,ingest_sequence,event_time,
                       available_to_engine_at,ingested_at
                FROM evidence_events
                WHERE relation_id=? AND runtime_eligible=1
                  AND ingest_sequence<=?
                ORDER BY ingest_sequence DESC
                LIMIT 1
                """,
                args,
            ).fetchone()
            event_horizon = c.execute(
                """
                SELECT event_id,event_time
                FROM evidence_events
                WHERE relation_id=? AND runtime_eligible=1
                  AND ingest_sequence<=?
                ORDER BY julianday(event_time) DESC,ingest_sequence DESC
                LIMIT 1
                """,
                args,
            ).fetchone()
            knowledge_horizon = c.execute(
                """
                SELECT event_id,available_to_engine_at
                FROM evidence_events
                WHERE relation_id=? AND runtime_eligible=1
                  AND ingest_sequence<=?
                ORDER BY julianday(available_to_engine_at) DESC,
                         ingest_sequence DESC
                LIMIT 1
                """,
                args,
            ).fetchone()
            ingest_horizon = c.execute(
                """
                SELECT event_id,ingested_at
                FROM evidence_events
                WHERE relation_id=? AND runtime_eligible=1
                  AND ingest_sequence<=?
                ORDER BY julianday(ingested_at) DESC,ingest_sequence DESC
                LIMIT 1
                """,
                args,
            ).fetchone()

        return {
            "schema": SOURCE_HORIZON_SCHEMA,
            "relation_id": relation_id,
            "runtime_eligible_only": True,
            "through_ingest_sequence": sequence,
            "included_event_count": count,
            "latest_ingested_event_id": (
                str(latest["event_id"]) if latest is not None else None
            ),
            "event_time_horizon": (
                str(event_horizon["event_time"])
                if event_horizon is not None
                else None
            ),
            "event_time_horizon_event_id": (
                str(event_horizon["event_id"])
                if event_horizon is not None
                else None
            ),
            "available_to_engine_horizon": (
                str(knowledge_horizon["available_to_engine_at"])
                if knowledge_horizon is not None
                else None
            ),
            "available_to_engine_horizon_event_id": (
                str(knowledge_horizon["event_id"])
                if knowledge_horizon is not None
                else None
            ),
            "ingested_at_horizon": (
                str(ingest_horizon["ingested_at"])
                if ingest_horizon is not None
                else None
            ),
            "ingested_at_horizon_event_id": (
                str(ingest_horizon["event_id"])
                if ingest_horizon is not None
                else None
            ),
            "inclusion_rule": (
                "runtime_eligible=1 and "
                "ingest_sequence<=through_ingest_sequence"
            ),
            "late_recovered_event_safe": True,
            "event_time_is_not_knowledge_time": True,
            "horizon_stamp_moves_relational_state": False,
        }

    def _latest_heads(
        self,
        relation_id: str,
        local_date: str,
        *,
        artifact_resolution: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        with self.store.connect() as c:
            previous = c.execute(
                """
                SELECT close_id,close_date,snapshot_id,source_horizon,
                       frozen,created_at
                FROM eod_closes
                WHERE relation_id=? AND close_date<? AND frozen=1
                ORDER BY close_date DESC LIMIT 1
                """,
                (relation_id, local_date),
            ).fetchone()
            formal = c.execute(
                """
                SELECT close_id,close_date,snapshot_id,source_horizon,
                       frozen,created_at
                FROM eod_closes
                WHERE relation_id=? AND close_date<=? AND frozen=1
                ORDER BY close_date DESC LIMIT 1
                """,
                (relation_id, local_date),
            ).fetchone()
            migrated_previous = c.execute(
                """
                SELECT migration_close_id,legacy_close_id,close_date,
                       source_horizon,final_close_receipt_ref,created_at
                FROM relational_migration_eod_closes
                WHERE relation_id=? AND close_date<?
                ORDER BY close_date DESC,created_at DESC LIMIT 1
                """,
                (relation_id, local_date),
            ).fetchone()
            migrated_formal = c.execute(
                """
                SELECT migration_close_id,legacy_close_id,close_date,
                       source_horizon,final_close_receipt_ref,created_at
                FROM relational_migration_eod_closes
                WHERE relation_id=? AND close_date<=?
                ORDER BY close_date DESC,created_at DESC LIMIT 1
                """,
                (relation_id, local_date),
            ).fetchone()
            migrated_day_checkpoint = c.execute(
                """
                SELECT * FROM relational_migration_day_checkpoints
                WHERE relation_id=? AND local_date=?
                ORDER BY created_at DESC LIMIT 1
                """,
                (relation_id, local_date),
            ).fetchone()
            next_day_checkpoint = c.execute(
                """
                SELECT * FROM relational_next_day_boot_checkpoints
                WHERE relation_id=? AND local_date=?
                """,
                (relation_id, local_date),
            ).fetchone()
            event = c.execute(
                """
                SELECT ingest_sequence,event_id,event_time,available_to_engine_at
                FROM evidence_events
                WHERE relation_id=? AND runtime_eligible=1
                ORDER BY ingest_sequence DESC LIMIT 1
                """,
                (relation_id,),
            ).fetchone()
            snapshot = c.execute(
                """
                SELECT s.snapshot_id,s.as_of_time,s.snapshot_kind
                FROM snapshots s
                LEFT JOIN relational_migration_wall_snapshots mw
                  ON mw.snapshot_id=s.snapshot_id
                WHERE s.relation_id=?
                  AND (
                    s.snapshot_kind!='migration'
                    OR COALESCE(mw.usable_as_current_seed,0)=1
                  )
                ORDER BY s.as_of_time DESC,s.created_at DESC LIMIT 1
                """,
                (relation_id,),
            ).fetchone()
            live_snapshot = c.execute(
                """
                SELECT s.snapshot_id,s.as_of_time,s.snapshot_kind
                FROM snapshots s
                LEFT JOIN relational_migration_wall_snapshots mw
                  ON mw.snapshot_id=s.snapshot_id
                WHERE s.relation_id=?
                  AND s.snapshot_kind IN ('live','post_event','migration')
                  AND (
                    s.snapshot_kind!='migration'
                    OR COALESCE(mw.usable_as_current_seed,0)=1
                  )
                ORDER BY s.as_of_time DESC,s.created_at DESC LIMIT 1
                """,
                (relation_id,),
            ).fetchone()
            calibration = c.execute(
                """
                SELECT calibration_id,post_snapshot_id,model_epoch,created_at
                FROM calibration_decisions
                WHERE relation_id=?
                ORDER BY created_at DESC,calibration_id DESC LIMIT 1
                """,
                (relation_id,),
            ).fetchone()
            action = c.execute(
                """
                SELECT action_id,event_id,domain,created_at
                FROM action_observations
                WHERE relation_id=?
                ORDER BY created_at DESC,action_id DESC LIMIT 1
                """,
                (relation_id,),
            ).fetchone()
            forecast = c.execute(
                """
                SELECT forecast_id,evidence_cutoff,status
                FROM forecasts
                WHERE relation_id=?
                ORDER BY created_at DESC LIMIT 1
                """,
                (relation_id,),
            ).fetchone()
            migration_seed = c.execute(
                """
                SELECT * FROM relational_migration_head_seeds
                WHERE relation_id=?
                ORDER BY as_of_local_date DESC,created_at DESC
                LIMIT 1
                """,
                (relation_id,),
            ).fetchone()
            migration_checkpoint = c.execute(
                """
                SELECT * FROM relational_migration_runtime_checkpoints
                WHERE relation_id=? AND usable_for_boot=1
                ORDER BY local_date DESC,created_at DESC
                LIMIT 1
                """,
                (relation_id,),
            ).fetchone()
            migration_wall_seed = c.execute(
                """
                SELECT import_id,snapshot_id,source_ref,source_revision_id,
                       source_status,source_horizon,source_local_date,
                       measurement_architecture,state_role,metadata_json
                FROM relational_migration_wall_snapshots
                WHERE relation_id=? AND usable_as_current_seed=1
                ORDER BY source_local_date DESC,created_at DESC
                LIMIT 1
                """,
                (relation_id,),
            ).fetchone()
        def _native_eod_item(row: Any) -> dict[str, Any] | None:
            if row is None:
                return None
            item = dict(row)
            item["source_origin"] = "native_verified_formal_close"
            item["native_eod_close"] = True
            item["frozen_formal_reference"] = bool(item.get("frozen"))
            return item

        def _migrated_eod_item(row: Any) -> dict[str, Any] | None:
            if row is None:
                return None
            item = dict(row)
            return {
                "close_id": item["migration_close_id"],
                "legacy_close_id": item["legacy_close_id"],
                "close_date": item["close_date"],
                "snapshot_id": None,
                "source_horizon": item["source_horizon"],
                "final_close_receipt_ref": item["final_close_receipt_ref"],
                "created_at": item.get("created_at"),
                "source_origin": "migrated_legacy_source",
                "native_eod_close": False,
                "frozen_formal_reference": True,
            }

        def _choose_eod(
            native_row: Any,
            migrated_row: Any,
        ) -> dict[str, Any] | None:
            native_item = _native_eod_item(native_row)
            migrated_item = _migrated_eod_item(migrated_row)
            if native_item is None:
                return migrated_item
            if migrated_item is None:
                return native_item
            if str(native_item.get("close_date") or "") >= str(
                migrated_item.get("close_date") or ""
            ):
                return native_item
            return migrated_item

        previous_item = _choose_eod(previous, migrated_previous)
        prior_resolution = {
            "schema": PRIOR_FORMAL_EOD_SCHEMA,
            "owner": "DayRolloverManager",
            "target_local_date": local_date,
            "status": (
                "RESOLVED"
                if previous_item is not None
                else "NO_PRIOR_FORMAL_EOD"
            ),
            "selected_close_id": (
                previous_item.get("close_id")
                if previous_item is not None
                else None
            ),
            "selected_close_date": (
                previous_item.get("close_date")
                if previous_item is not None
                else None
            ),
            "selected_source_origin": (
                previous_item.get("source_origin")
                if previous_item is not None
                else None
            ),
            "selection_rule": (
                "latest_frozen_verified_close_strictly_before_local_date; "
                "native_close_preferred_on_exact_date_tie"
            ),
            "current_day_close_excluded": True,
            "frozen_reference_required": True,
            "late_evidence_rewrites_formal_close": False,
            "analytics_may_start_before_resolution": False,
            "native_candidate_present": previous is not None,
            "migrated_candidate_present": migrated_previous is not None,
        }
        formal_item = _choose_eod(formal, migrated_formal)
        migration_day_checkpoint_item = (
            dict(migrated_day_checkpoint)
            if migrated_day_checkpoint is not None
            else None
        )
        next_day_checkpoint_item = (
            self._next_day_checkpoint_row(
                next_day_checkpoint
            )
            if next_day_checkpoint is not None
            else None
        )
        migration_seed_item = dict(migration_seed) if migration_seed else None
        if migration_seed_item is not None:
            migration_seed_item["seed"] = _decode(
                migration_seed_item.pop("seed_json"),
                {},
            )
            migration_seed_item["metadata"] = _decode(
                migration_seed_item.pop("metadata_json"),
                {},
            )
        migration_checkpoint_item = (
            self._migration_checkpoint_row(migration_checkpoint)
            if migration_checkpoint is not None
            else None
        )
        migration_wall_seed_item = (
            dict(migration_wall_seed)
            if migration_wall_seed is not None
            else None
        )
        if migration_wall_seed_item is not None:
            migration_wall_seed_item["metadata"] = _decode(
                migration_wall_seed_item.pop("metadata_json"),
                {},
            )
            migration_wall_seed_item["source_origin"] = (
                "migrated_legacy_source"
            )
            migration_wall_seed_item["native_wall_generated"] = False
        result = {
            "prior_formal_eod": previous_item,
            "prior_formal_eod_resolution": prior_resolution,
            "formal_eod": formal_item,
            "migration_day_checkpoint": migration_day_checkpoint_item,
            "next_day_boot_checkpoint":
                next_day_checkpoint_item,
            "latest_event": dict(event) if event else None,
            "latest_snapshot": dict(snapshot) if snapshot else None,
            "latest_live_snapshot": (
                dict(live_snapshot) if live_snapshot else None
            ),
            "latest_calibration": (
                dict(calibration) if calibration else None
            ),
            "latest_action": dict(action) if action else None,
            "latest_forecast": dict(forecast) if forecast else None,
            "migration_head_seed": migration_seed_item,
            "migration_runtime_checkpoint": migration_checkpoint_item,
            "migration_wall_seed": migration_wall_seed_item,
            "artifact_resolution": artifact_resolution
            or {
                "schema": ARTIFACT_RESOLVER_SCHEMA,
                "owner": "ArtifactResolver",
                "relation_id": relation_id,
                "local_date": local_date,
                "candidate_count": 0,
                "artifact_keys": [],
                "selected": {},
                "rejected": [],
                "blocking_keys": [],
                "status": "NO_OP",
                "filesystem_mtime_used": False,
                "registration_time_is_not_version_authority": True,
                "missing_required_artifact_falls_back_to_stale": False,
                "stale_runtime_pointer_rewritten": False,
                "stale_runtime_head_self_heal_performed": False,
            },
        }
        result["canonical_heads"] = self._resolve_canonical_heads(
            result,
            local_date,
        )
        return result

    @staticmethod
    def _canonical_head(
        head_key: str,
        *,
        record: dict[str, Any] | None,
        head_id: str | None,
        head_kind: str,
        as_of: str | None,
        source_origin: str,
        detail: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        resolved = bool(record is not None and head_id)
        return {
            "head_key": head_key,
            "status": "RESOLVED" if resolved else "NO_HEAD",
            "head_id": head_id if resolved else None,
            "head_kind": head_kind,
            "as_of": as_of if resolved else None,
            "source_origin": source_origin if resolved else None,
            "detail": dict(detail or {}) if resolved else {},
        }

    def _resolve_canonical_heads(
        self,
        raw_heads: dict[str, Any],
        local_date: str,
    ) -> dict[str, Any]:
        formal = raw_heads.get("formal_eod")
        timeline = raw_heads.get("latest_event")
        live_wall = raw_heads.get("latest_live_snapshot")
        overlay = raw_heads.get("latest_snapshot")
        calibration = raw_heads.get("latest_calibration")
        action = raw_heads.get("latest_action")
        artifact_resolution = raw_heads.get("artifact_resolution") or {}
        artifact_selected = artifact_resolution.get("selected") or {}
        artifact_calibration = artifact_selected.get("calibration")
        artifact_simulator = artifact_selected.get("simulator")
        artifact_weekly_goal = artifact_selected.get("weekly_goal")

        overlay_origin = "native_snapshot"
        if (
            isinstance(overlay, dict)
            and overlay.get("snapshot_kind") == "migration"
        ):
            overlay_origin = "migrated_legacy_source"
        live_origin = "native_snapshot"
        if (
            isinstance(live_wall, dict)
            and live_wall.get("snapshot_kind") == "migration"
        ):
            live_origin = "migrated_legacy_source"

        heads = {
            "formal_eod": self._canonical_head(
                "formal_eod",
                record=formal,
                head_id=(
                    str(formal.get("close_id") or "")
                    if isinstance(formal, dict)
                    else None
                ),
                head_kind="formal_eod_close",
                as_of=(
                    str(formal.get("close_date") or "")
                    if isinstance(formal, dict)
                    else None
                ),
                source_origin=(
                    str(formal.get("source_origin") or "")
                    if isinstance(formal, dict)
                    else ""
                ),
                detail={
                    "frozen_formal_reference": bool(
                        (formal or {}).get("frozen_formal_reference")
                    )
                },
            ),
            "current_timeline": self._canonical_head(
                "current_timeline",
                record=timeline,
                head_id=(
                    str(timeline.get("event_id") or "")
                    if isinstance(timeline, dict)
                    else None
                ),
                head_kind="event_ledger_horizon",
                as_of=(
                    str(timeline.get("event_time") or "")
                    if isinstance(timeline, dict)
                    else None
                ),
                source_origin="native_event_ledger",
                detail={
                    "ingest_sequence": int(
                        (timeline or {}).get("ingest_sequence") or 0
                    ),
                    "available_to_engine_at": (
                        (timeline or {}).get("available_to_engine_at")
                    ),
                },
            ),
            "current_live_wall": self._canonical_head(
                "current_live_wall",
                record=live_wall,
                head_id=(
                    str(live_wall.get("snapshot_id") or "")
                    if isinstance(live_wall, dict)
                    else None
                ),
                head_kind="live_wall_snapshot",
                as_of=(
                    str(live_wall.get("as_of_time") or "")
                    if isinstance(live_wall, dict)
                    else None
                ),
                source_origin=live_origin,
                detail={
                    "snapshot_kind": (
                        (live_wall or {}).get("snapshot_kind")
                    )
                },
            ),
            "master_wall_overlay": self._canonical_head(
                "master_wall_overlay",
                record=overlay,
                head_id=(
                    str(overlay.get("snapshot_id") or "")
                    if isinstance(overlay, dict)
                    else None
                ),
                head_kind="master_wall_overlay_snapshot",
                as_of=(
                    str(overlay.get("as_of_time") or "")
                    if isinstance(overlay, dict)
                    else None
                ),
                source_origin=overlay_origin,
                detail={
                    "snapshot_kind": (overlay or {}).get("snapshot_kind")
                },
            ),
            "weekly_goal": self._canonical_head(
                "weekly_goal",
                record=artifact_weekly_goal,
                head_id=(
                    str(artifact_weekly_goal.get("artifact_id") or "")
                    if isinstance(artifact_weekly_goal, dict)
                    else None
                ),
                head_kind="runtime_artifact:weekly_goal",
                as_of=(
                    str(artifact_weekly_goal.get("as_of") or "")
                    if isinstance(artifact_weekly_goal, dict)
                    else None
                ),
                source_origin="artifact_resolver",
                detail={
                    "version": (
                        (artifact_weekly_goal or {}).get("version")
                    ),
                    "semantic_schema": (
                        (artifact_weekly_goal or {}).get(
                            "semantic_schema"
                        )
                    ),
                },
            ),
            "calibration": self._canonical_head(
                "calibration",
                record=(
                    artifact_calibration
                    if artifact_calibration is not None
                    else calibration
                ),
                head_id=(
                    str(artifact_calibration.get("artifact_id") or "")
                    if isinstance(artifact_calibration, dict)
                    else (
                        str(calibration.get("calibration_id") or "")
                        if isinstance(calibration, dict)
                        else None
                    )
                ),
                head_kind=(
                    "runtime_artifact:calibration"
                    if artifact_calibration is not None
                    else "calibration_decision"
                ),
                as_of=(
                    str(artifact_calibration.get("as_of") or "")
                    if isinstance(artifact_calibration, dict)
                    else (
                        str(calibration.get("created_at") or "")
                        if isinstance(calibration, dict)
                        else None
                    )
                ),
                source_origin=(
                    "artifact_resolver"
                    if artifact_calibration is not None
                    else "native_calibration_store"
                ),
                detail=(
                    {
                        "version": artifact_calibration.get("version"),
                        "semantic_schema": artifact_calibration.get(
                            "semantic_schema"
                        ),
                        "status": artifact_calibration.get("status"),
                        "compatibility_marker": artifact_calibration.get(
                            "compatibility_marker"
                        ),
                    }
                    if artifact_calibration is not None
                    else {
                        "post_snapshot_id": (
                            (calibration or {}).get("post_snapshot_id")
                        ),
                        "model_epoch": (
                            (calibration or {}).get("model_epoch")
                        ),
                    }
                ),
            ),
            "simulator": self._canonical_head(
                "simulator",
                record=artifact_simulator,
                head_id=(
                    str(artifact_simulator.get("artifact_id") or "")
                    if isinstance(artifact_simulator, dict)
                    else None
                ),
                head_kind="runtime_artifact:simulator",
                as_of=(
                    str(artifact_simulator.get("as_of") or "")
                    if isinstance(artifact_simulator, dict)
                    else None
                ),
                source_origin="artifact_resolver",
                detail={
                    "version": (artifact_simulator or {}).get("version"),
                    "semantic_schema": (
                        (artifact_simulator or {}).get("semantic_schema")
                    ),
                    "status": (artifact_simulator or {}).get("status"),
                    "compatibility_marker": (
                        (artifact_simulator or {}).get(
                            "compatibility_marker"
                        )
                    ),
                },
            ),
            "action": self._canonical_head(
                "action",
                record=action,
                head_id=(
                    str(action.get("action_id") or "")
                    if isinstance(action, dict)
                    else None
                ),
                head_kind="action_observation",
                as_of=(
                    str(action.get("created_at") or "")
                    if isinstance(action, dict)
                    else None
                ),
                source_origin="native_action_store",
                detail={
                    "event_id": (action or {}).get("event_id"),
                    "domain": (action or {}).get("domain"),
                },
            ),
        }
        missing = [
            key
            for key, value in heads.items()
            if value["status"] == "NO_HEAD"
        ]
        return {
            "schema": CURRENT_HEADS_SCHEMA,
            "owner": "CurrentHeadResolver",
            "relation_local_date": local_date,
            "required_head_keys": list(heads.keys()),
            "heads": heads,
            "resolved_head_count": len(heads) - len(missing),
            "missing_head_keys": missing,
            "resolution_complete": True,
            "missing_heads_are_explicit": True,
            "supersession_history_included": False,
            "supersession_tracking": None,
            "artifact_anti_staleness_resolution_included": True,
            "artifact_anti_staleness_resolution": artifact_resolution,
            "anti_staleness_repair_performed": False,
            "stale_runtime_head_self_heal_performed": False,
        }

    def _runtime_formal_pointer(
        self,
        relation_id: str,
        close_id: str | None,
    ) -> dict[str, Any] | None:
        pointer = str(close_id or "").strip()
        if not pointer:
            return None
        with self.store.connect() as c:
            native = c.execute(
                """
                SELECT close_id,close_date,frozen
                FROM eod_closes
                WHERE relation_id=? AND close_id=?
                """,
                (relation_id, pointer),
            ).fetchone()
            if native is not None:
                return {
                    "head_id": str(native["close_id"]),
                    "head_date": str(native["close_date"]),
                    "source_origin": "native_verified_formal_close",
                    "validated": bool(native["frozen"]),
                }
            migrated = c.execute(
                """
                SELECT migration_close_id,close_date
                FROM relational_migration_eod_closes
                WHERE relation_id=? AND migration_close_id=?
                """,
                (relation_id, pointer),
            ).fetchone()
            if migrated is not None:
                return {
                    "head_id": str(migrated["migration_close_id"]),
                    "head_date": str(migrated["close_date"]),
                    "source_origin": "migrated_legacy_source",
                    "validated": True,
                }
        return {
            "head_id": pointer,
            "head_date": None,
            "source_origin": "unresolved_runtime_pointer",
            "validated": False,
        }

    def _self_heal_stale_runtime_head(
        self,
        relation_id: str,
        run_id: str,
        canonical_heads: dict[str, Any],
    ) -> dict[str, Any]:
        formal = (canonical_heads.get("heads") or {}).get("formal_eod") or {}
        with self.store.connect() as c:
            persisted = c.execute(
                """
                SELECT formal_eod_close_id,local_date,status
                FROM relational_runtime_heads
                WHERE relation_id=?
                """,
                (relation_id,),
            ).fetchone()

        base = {
            "schema": STALE_HEAD_SELF_HEAL_SCHEMA,
            "owner": "CurrentHeadResolver",
            "relation_id": relation_id,
            "run_id": run_id,
            "pointer_key": "formal_eod_close_id",
            "source_error_code": "AUDIT-STALE-RUNTIME-HEAD-002",
            "native_error_code": "MSC-RC-STALE-RUNTIME-HEAD-001",
            "authoritative_frozen_formal_overrides_stale_pointer": True,
            "absence_inferred_from_stale_pointer": False,
            "local_date_rewritten": False,
            "timeline_pointer_rewritten": False,
            "live_wall_pointer_rewritten": False,
            "master_wall_pointer_rewritten": False,
        }

        if persisted is None:
            result = {
                **base,
                "status": "NO_OP_INITIALIZE",
                "performed": False,
                "repair_id": None,
                "pointer_before": None,
                "pointer_after": formal.get("head_id"),
                "reason": "no persisted runtime head exists yet",
            }
            canonical_heads["stale_runtime_head_self_heal_performed"] = False
            canonical_heads["stale_runtime_head_self_heal"] = result
            return result

        if formal.get("status") != "RESOLVED":
            result = {
                **base,
                "status": "NO_OP_NO_AUTHORITATIVE_FORMAL",
                "performed": False,
                "repair_id": None,
                "pointer_before": persisted["formal_eod_close_id"],
                "pointer_after": persisted["formal_eod_close_id"],
                "reason": "no authoritative frozen formal head resolved",
            }
            canonical_heads["stale_runtime_head_self_heal_performed"] = False
            canonical_heads["stale_runtime_head_self_heal"] = result
            return result

        authoritative_id = str(formal.get("head_id") or "").strip()
        authoritative_date = str(formal.get("as_of") or "").strip()
        authoritative_origin = str(
            formal.get("source_origin") or ""
        ).strip()
        frozen_reference = bool(
            (formal.get("detail") or {}).get("frozen_formal_reference")
        )
        if (
            not authoritative_id
            or not authoritative_date
            or not frozen_reference
            or authoritative_origin not in {
                "native_verified_formal_close",
                "migrated_legacy_source",
            }
        ):
            result = {
                **base,
                "status": "BLOCKED",
                "performed": False,
                "repair_id": None,
                "pointer_before": persisted["formal_eod_close_id"],
                "pointer_after": persisted["formal_eod_close_id"],
                "reason": "authoritative formal candidate is not validated/frozen",
            }
            canonical_heads["stale_runtime_head_self_heal_performed"] = False
            canonical_heads["stale_runtime_head_self_heal"] = result
            return result

        stale_id = str(
            persisted["formal_eod_close_id"] or ""
        ).strip() or None
        stale_item = self._runtime_formal_pointer(
            relation_id,
            stale_id,
        )
        if stale_id == authoritative_id:
            result = {
                **base,
                "status": "CURRENT",
                "performed": False,
                "repair_id": None,
                "pointer_before": stale_id,
                "pointer_before_date": (
                    stale_item.get("head_date") if stale_item else None
                ),
                "pointer_after": authoritative_id,
                "pointer_after_date": authoritative_date,
                "authoritative_source_origin": authoritative_origin,
                "reason": "persisted formal pointer is already canonical",
            }
            canonical_heads["stale_runtime_head_self_heal_performed"] = False
            canonical_heads["stale_runtime_head_self_heal"] = result
            return result

        stale_date = (
            str(stale_item.get("head_date") or "").strip()
            if stale_item is not None
            else ""
        )
        if stale_date and stale_date > authoritative_date:
            result = {
                **base,
                "status": "BLOCKED",
                "performed": False,
                "repair_id": None,
                "pointer_before": stale_id,
                "pointer_before_date": stale_date,
                "pointer_after": stale_id,
                "pointer_after_date": stale_date,
                "authoritative_candidate_id": authoritative_id,
                "authoritative_candidate_date": authoritative_date,
                "reason": "refusing formal-head downgrade from newer persisted pointer",
            }
            canonical_heads["stale_runtime_head_self_heal_performed"] = False
            canonical_heads["stale_runtime_head_self_heal"] = result
            return result

        repair_id = "rel-head-repair-" + uuid.uuid4().hex
        created_at = utcnow()
        with self.store.connect() as c:
            c.execute(
                """
                UPDATE relational_runtime_heads
                SET formal_eod_close_id=?,status='HEAD_SELF_HEALED',
                    updated_at=?
                WHERE relation_id=?
                """,
                (
                    authoritative_id,
                    created_at,
                    relation_id,
                ),
            )
            c.execute(
                """
                INSERT INTO relational_runtime_head_repairs(
                    repair_id,relation_id,pointer_key,stale_head_id,
                    stale_head_date,authoritative_head_id,
                    authoritative_head_date,authoritative_source_origin,
                    trigger_run_id,repair_reason,source_error_code,
                    created_at
                ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)
                """,
                (
                    repair_id,
                    relation_id,
                    "formal_eod_close_id",
                    stale_id,
                    stale_date or None,
                    authoritative_id,
                    authoritative_date,
                    authoritative_origin,
                    run_id,
                    "newer_authoritative_frozen_formal_artifact",
                    "AUDIT-STALE-RUNTIME-HEAD-002",
                    created_at,
                ),
            )

        result = {
            **base,
            "status": "HEALED",
            "performed": True,
            "repair_id": repair_id,
            "pointer_before": stale_id,
            "pointer_before_date": stale_date or None,
            "pointer_before_validated": (
                bool(stale_item.get("validated"))
                if stale_item is not None
                else False
            ),
            "pointer_after": authoritative_id,
            "pointer_after_date": authoritative_date,
            "authoritative_source_origin": authoritative_origin,
            "reason": "newer_authoritative_frozen_formal_artifact",
        }
        canonical_heads["stale_runtime_head_self_heal_performed"] = True
        canonical_heads["stale_runtime_head_self_heal"] = result
        return result

    def _track_head_supersessions(
        self,
        relation_id: str,
        run_id: str,
        canonical_heads: dict[str, Any],
    ) -> dict[str, Any]:
        if canonical_heads.get("schema") != CURRENT_HEADS_SCHEMA:
            raise ValueError(
                "MSC-RC-HEAD-SUPERSESSION-001: invalid current-head registry"
            )
        registry_heads = canonical_heads.get("heads") or {}
        initial_assignments: list[dict[str, Any]] = []
        supersessions: list[dict[str, Any]] = []
        unchanged: list[str] = []
        no_head: list[dict[str, Any]] = []
        now_value = utcnow()

        with self.store.connect() as c:
            for head_key in canonical_heads.get("required_head_keys") or []:
                resolved = registry_heads.get(head_key) or {}
                status = resolved.get("status")
                current = c.execute(
                    """
                    SELECT * FROM relational_canonical_head_state
                    WHERE relation_id=? AND head_key=?
                    """,
                    (relation_id, head_key),
                ).fetchone()

                if status == "NO_HEAD":
                    no_head.append(
                        {
                            "head_key": head_key,
                            "prior_resolved_head_preserved": (
                                str(current["head_id"])
                                if current is not None
                                else None
                            ),
                            "state_mutated": False,
                        }
                    )
                    continue
                if status != "RESOLVED":
                    raise RuntimeError(
                        "MSC-RC-HEAD-SUPERSESSION-001: "
                        "unsupported canonical head status"
                    )

                new_head_id = str(resolved.get("head_id") or "").strip()
                if not new_head_id:
                    raise RuntimeError(
                        "MSC-RC-HEAD-SUPERSESSION-001: "
                        "resolved head is missing identity"
                    )
                new_kind = str(resolved.get("head_kind") or "").strip()
                new_as_of = (
                    str(resolved.get("as_of") or "").strip() or None
                )
                new_origin = (
                    str(resolved.get("source_origin") or "").strip()
                    or None
                )

                if current is None:
                    c.execute(
                        """
                        INSERT INTO relational_canonical_head_state(
                            relation_id,head_key,head_id,head_kind,as_of,
                            source_origin,first_seen_run_id,last_seen_run_id,
                            first_seen_at,updated_at
                        ) VALUES(?,?,?,?,?,?,?,?,?,?)
                        """,
                        (
                            relation_id,
                            head_key,
                            new_head_id,
                            new_kind,
                            new_as_of,
                            new_origin,
                            run_id,
                            run_id,
                            now_value,
                            now_value,
                        ),
                    )
                    initial_assignments.append(
                        {
                            "head_key": head_key,
                            "head_id": new_head_id,
                            "head_kind": new_kind,
                            "as_of": new_as_of,
                            "source_origin": new_origin,
                        }
                    )
                    continue

                old_head_id = str(current["head_id"] or "")
                if old_head_id == new_head_id:
                    c.execute(
                        """
                        UPDATE relational_canonical_head_state
                        SET last_seen_run_id=?,updated_at=?
                        WHERE relation_id=? AND head_key=?
                        """,
                        (
                            run_id,
                            now_value,
                            relation_id,
                            head_key,
                        ),
                    )
                    unchanged.append(head_key)
                    continue

                supersession_id = "rel-head-sup-" + uuid.uuid4().hex
                c.execute(
                    """
                    INSERT INTO relational_head_supersessions(
                        supersession_id,relation_id,head_key,
                        superseded_head_id,superseding_head_id,
                        superseded_head_kind,superseding_head_kind,
                        superseded_as_of,superseding_as_of,
                        superseded_source_origin,superseding_source_origin,
                        trigger_run_id,reason,created_at
                    ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                    """,
                    (
                        supersession_id,
                        relation_id,
                        head_key,
                        old_head_id,
                        new_head_id,
                        str(current["head_kind"] or ""),
                        new_kind,
                        current["as_of"],
                        new_as_of,
                        current["source_origin"],
                        new_origin,
                        run_id,
                        "new_resolved_canonical_head",
                        now_value,
                    ),
                )
                c.execute(
                    """
                    UPDATE relational_canonical_head_state
                    SET head_id=?,head_kind=?,as_of=?,source_origin=?,
                        last_seen_run_id=?,updated_at=?
                    WHERE relation_id=? AND head_key=?
                    """,
                    (
                        new_head_id,
                        new_kind,
                        new_as_of,
                        new_origin,
                        run_id,
                        now_value,
                        relation_id,
                        head_key,
                    ),
                )
                supersessions.append(
                    {
                        "supersession_id": supersession_id,
                        "head_key": head_key,
                        "superseded_head_id": old_head_id,
                        "superseding_head_id": new_head_id,
                        "superseded_head_kind": str(
                            current["head_kind"] or ""
                        ),
                        "superseding_head_kind": new_kind,
                        "superseded_as_of": current["as_of"],
                        "superseding_as_of": new_as_of,
                        "superseded_source_origin": current[
                            "source_origin"
                        ],
                        "superseding_source_origin": new_origin,
                        "trigger_run_id": run_id,
                        "reason": "new_resolved_canonical_head",
                    }
                )

        tracking = {
            "schema": HEAD_SUPERSESSION_SCHEMA,
            "owner": "CurrentHeadResolver",
            "relation_id": relation_id,
            "run_id": run_id,
            "initial_assignments": initial_assignments,
            "supersessions": supersessions,
            "unchanged_head_keys": unchanged,
            "no_head_results": no_head,
            "initial_assignment_is_not_supersession": True,
            "same_head_reboot_creates_supersession": False,
            "no_head_erases_prior_resolved_lineage": False,
            "append_only_history": True,
            "anti_staleness_repair_performed": False,
            "stale_runtime_head_self_heal_performed": False,
        }
        canonical_heads["supersession_history_included"] = True
        canonical_heads["supersession_tracking"] = tracking
        return tracking

    def _persist_runtime_boot_state(
        self,
        *,
        relation_id: str,
        local_date: str,
        run_id: str,
        source_horizon: int,
        heads: dict[str, Any],
    ) -> dict[str, Any]:
        prior_id = (heads.get("prior_formal_eod") or {}).get(
            "close_id"
        )
        formal_id = (heads.get("formal_eod") or {}).get("close_id")
        snapshot_id = (heads.get("latest_snapshot") or {}).get(
            "snapshot_id"
        )
        forecast_id = (heads.get("latest_forecast") or {}).get(
            "forecast_id"
        )
        with self.store.connect() as c:
            c.execute(
                """
                INSERT INTO relational_runtime_heads(
                    relation_id,local_date,prior_formal_eod_close_id,
                    formal_eod_close_id,latest_event_sequence,
                    latest_snapshot_id,latest_forecast_id,
                    latest_boot_receipt_id,
                    latest_writeback_receipt_id,latest_run_id,
                    status,updated_at
                ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)
                ON CONFLICT(relation_id) DO UPDATE SET
                    local_date=excluded.local_date,
                    prior_formal_eod_close_id=
                        excluded.prior_formal_eod_close_id,
                    formal_eod_close_id=
                        excluded.formal_eod_close_id,
                    latest_event_sequence=
                        excluded.latest_event_sequence,
                    latest_snapshot_id=excluded.latest_snapshot_id,
                    latest_forecast_id=excluded.latest_forecast_id,
                    latest_run_id=excluded.latest_run_id,
                    status=excluded.status,
                    updated_at=excluded.updated_at
                """,
                (
                    relation_id,
                    local_date,
                    prior_id,
                    formal_id,
                    int(source_horizon),
                    snapshot_id,
                    forecast_id,
                    None,
                    None,
                    run_id,
                    "BOOT_PREPARED",
                    utcnow(),
                ),
            )
            row = c.execute(
                """
                SELECT * FROM relational_runtime_heads
                WHERE relation_id=?
                """,
                (relation_id,),
            ).fetchone()
        return dict(row)

    def _readback_boot_state(
        self,
        *,
        relation_id: str,
        local_date: str,
        run_id: str,
        source_horizon: int,
        heads: dict[str, Any],
        daily_state: dict[str, Any],
        event_register: dict[str, Any],
    ) -> dict[str, Any]:
        with self.store.connect() as c:
            runtime_head = c.execute(
                """
                SELECT * FROM relational_runtime_heads
                WHERE relation_id=?
                """,
                (relation_id,),
            ).fetchone()
            run = c.execute(
                """
                SELECT * FROM relational_runtime_runs
                WHERE run_id=? AND relation_id=?
                """,
                (run_id, relation_id),
            ).fetchone()
            daily = c.execute(
                """
                SELECT * FROM relational_daily_states
                WHERE relation_id=? AND local_date=?
                """,
                (relation_id, local_date),
            ).fetchone()
            register = c.execute(
                """
                SELECT * FROM relational_current_day_event_registers
                WHERE relation_id=? AND local_date=?
                """,
                (relation_id, local_date),
            ).fetchone()
            prior_stages = c.execute(
                """
                SELECT stage,status FROM relational_stage_results
                WHERE run_id=? AND phase='pre_analytic'
                ORDER BY ordinal
                """,
                (run_id,),
            ).fetchall()

        expected_prior = [
            stage
            for stage in PRE_ANALYTIC_STAGES
            if stage not in {
                "READBACK_VERIFY_BOOT_STATE",
                "WRITE_BOOT_RECEIPT",
            }
        ]
        actual_prior = [str(row["stage"]) for row in prior_stages]
        stage_statuses = {
            str(row["stage"]): str(row["status"])
            for row in prior_stages
        }
        prior_statuses_valid = all(
            status not in {"BLOCKED", "FAIL"}
            for status in stage_statuses.values()
        )
        expected_prior_id = (
            (heads.get("prior_formal_eod") or {}).get("close_id")
        )
        expected_formal_id = (
            (heads.get("formal_eod") or {}).get("close_id")
        )
        expected_snapshot_id = (
            (heads.get("latest_snapshot") or {}).get("snapshot_id")
        )
        expected_forecast_id = (
            (heads.get("latest_forecast") or {}).get("forecast_id")
        )

        checks = {
            "runtime_head_exists": runtime_head is not None,
            "run_exists": run is not None,
            "daily_state_exists": daily is not None,
            "event_register_exists": register is not None,
            "runtime_date_matches": (
                runtime_head is not None
                and str(runtime_head["local_date"]) == local_date
            ),
            "runtime_run_matches": (
                runtime_head is not None
                and str(runtime_head["latest_run_id"] or "") == run_id
            ),
            "runtime_status_boot_prepared": (
                runtime_head is not None
                and str(runtime_head["status"]) == "BOOT_PREPARED"
            ),
            "source_horizon_matches": (
                runtime_head is not None
                and int(runtime_head["latest_event_sequence"] or 0)
                == int(source_horizon)
            ),
            "prior_formal_head_matches": (
                runtime_head is not None
                and str(
                    runtime_head["prior_formal_eod_close_id"] or ""
                )
                == str(expected_prior_id or "")
            ),
            "formal_head_matches": (
                runtime_head is not None
                and str(runtime_head["formal_eod_close_id"] or "")
                == str(expected_formal_id or "")
            ),
            "snapshot_head_matches": (
                runtime_head is not None
                and str(runtime_head["latest_snapshot_id"] or "")
                == str(expected_snapshot_id or "")
            ),
            "forecast_head_matches": (
                runtime_head is not None
                and str(runtime_head["latest_forecast_id"] or "")
                == str(expected_forecast_id or "")
            ),
            "run_date_matches": (
                run is not None
                and str(run["local_date"]) == local_date
            ),
            "run_status_running": (
                run is not None
                and str(run["status"]) == "RUNNING"
            ),
            "run_source_horizon_matches": (
                run is not None
                and int(run["source_horizon_sequence"] or 0)
                == int(source_horizon)
            ),
            "current_run_boot_receipt_not_yet_linked": (
                run is not None
                and not str(run["boot_receipt_id"] or "")
            ),
            "prior_verified_receipt_pointer_preserved_until_new_receipt": (
                runtime_head is not None
            ),
            "daily_state_id_matches": (
                daily is not None
                and str(daily["daily_state_id"])
                == str(daily_state.get("daily_state_id") or "")
            ),
            "event_register_id_matches": (
                register is not None
                and str(register["event_register_id"])
                == str(
                    event_register.get("event_register_id") or ""
                )
            ),
            "preflight_prior_stage_order_matches": (
                actual_prior == expected_prior
            ),
            "preflight_prior_stage_statuses_valid": (
                prior_statuses_valid
            ),
        }
        status = "PASS" if all(checks.values()) else "BLOCKED"
        return {
            "schema": BOOT_READBACK_SCHEMA,
            "owner": "BootGate",
            "source_contract": COLD_START_SOURCE_CONTRACT,
            "relation_id": relation_id,
            "run_id": run_id,
            "local_date": local_date,
            "status": status,
            "checks": checks,
            "prior_stage_statuses": stage_statuses,
            "prior_stage_count": len(actual_prior),
            "expected_prior_stage_count": len(expected_prior),
            "analytics_started": False,
            "receipt_written": False,
            "error_code": (
                None
                if status == "PASS"
                else "MSC-RC-BOOT-RECEIPT-001"
            ),
        }

    def _read_receipt(
        self,
        *,
        receipt_id: str,
        relation_id: str,
        run_id: str,
    ) -> dict[str, Any] | None:
        with self.store.connect() as c:
            row = c.execute(
                """
                SELECT * FROM relational_runtime_receipts
                WHERE receipt_id=? AND relation_id=? AND run_id=?
                """,
                (receipt_id, relation_id, run_id),
            ).fetchone()
        if row is None:
            return None
        item = dict(row)
        item["payload"] = _decode(item.pop("payload_json"), {})
        return item

    def _evaluate_analytics_boot_gate(
        self,
        *,
        relation_id: str,
        run_id: str,
        boot_receipt_id: str,
        execution_plan: dict[str, Any],
        boot_receipt_verification: dict[str, Any],
    ) -> dict[str, Any]:
        durable_receipt = self._read_receipt(
            receipt_id=boot_receipt_id,
            relation_id=relation_id,
            run_id=run_id,
        )
        with self.store.connect() as c:
            run = c.execute(
                """
                SELECT * FROM relational_runtime_runs
                WHERE run_id=? AND relation_id=?
                """,
                (run_id, relation_id),
            ).fetchone()
            head = c.execute(
                """
                SELECT * FROM relational_runtime_heads
                WHERE relation_id=?
                """,
                (relation_id,),
            ).fetchone()
            preflight_rows = c.execute(
                """
                SELECT ordinal,stage,status
                FROM relational_stage_results
                WHERE run_id=? AND phase='pre_analytic'
                ORDER BY ordinal
                """,
                (run_id,),
            ).fetchall()
            analytic_count = int(
                c.execute(
                    """
                    SELECT COUNT(*) FROM relational_stage_results
                    WHERE run_id=? AND phase='analytic'
                    """,
                    (run_id,),
                ).fetchone()[0]
            )
            feature_count = int(
                c.execute(
                    """
                    SELECT COUNT(*) FROM relational_feature_results
                    WHERE run_id=?
                    """,
                    (run_id,),
                ).fetchone()[0]
            )

        hard_gate = execution_plan.get("hard_gate") or {}
        required_steps = list(
            hard_gate.get("required_steps") or []
        )
        source_rows = [
            row
            for row in preflight_rows
            if str(row["stage"]) in set(required_steps)
        ]
        source_step_order = [
            str(row["stage"]) for row in source_rows
        ]
        source_step_statuses = {
            str(row["stage"]): str(row["status"])
            for row in source_rows
        }
        source_steps_nonblocking = all(
            status not in {"BLOCKED", "FAIL"}
            for status in source_step_statuses.values()
        )

        receipt_payload = (
            durable_receipt.get("payload")
            if durable_receipt is not None
            else None
        )
        checks = {
            "execution_plan_loaded": (
                execution_plan.get("status") == "PASS"
                and execution_plan.get("plan_loaded") is True
            ),
            "hard_gate_name_matches": (
                hard_gate.get("name")
                == "PRE_ANALYTIC_BOOT_COMMIT"
            ),
            "hard_gate_blocks_until_pass": (
                hard_gate.get("analytics_blocked_until_pass")
                is True
            ),
            "hard_gate_failure_behavior_matches": (
                hard_gate.get("failure_behavior")
                == "STOP_BEFORE_ANALYTICS_AND_REPORT_FAIL"
            ),
            "source_required_steps_complete": (
                source_step_order == required_steps
            ),
            "source_required_steps_nonblocking": (
                source_steps_nonblocking
            ),
            "durable_boot_receipt_exists": (
                durable_receipt is not None
            ),
            "durable_boot_receipt_pass": (
                durable_receipt is not None
                and durable_receipt.get("receipt_kind") == "BOOT"
                and durable_receipt.get("status") == "PASS"
                and isinstance(receipt_payload, dict)
                and receipt_payload.get("schema") == BOOT_SCHEMA
                and receipt_payload.get("status") == "PASS"
            ),
            "durable_boot_receipt_matches_run": (
                isinstance(receipt_payload, dict)
                and receipt_payload.get("receipt_id")
                == boot_receipt_id
                and receipt_payload.get("run_id") == run_id
                and receipt_payload.get("relation_id")
                == relation_id
            ),
            "receipt_proves_no_preboot_analytics": (
                isinstance(receipt_payload, dict)
                and receipt_payload.get(
                    "analytics_started_before_receipt"
                )
                is False
            ),
            "receipt_durable_readback_verified": (
                boot_receipt_verification.get("status") == "PASS"
                and boot_receipt_verification.get("receipt_id")
                == boot_receipt_id
                and boot_receipt_verification.get(
                    "receipt_readback_verified"
                )
                is True
            ),
            "run_is_current_and_running": (
                run is not None
                and str(run["status"]) == "RUNNING"
                and str(run["boot_receipt_id"] or "")
                == boot_receipt_id
            ),
            "runtime_head_is_boot_verified": (
                head is not None
                and str(head["latest_run_id"] or "") == run_id
                and str(head["latest_boot_receipt_id"] or "")
                == boot_receipt_id
                and str(head["status"]) == "BOOT_VERIFIED"
            ),
            "analytics_not_started": analytic_count == 0,
            "feature_outputs_not_started": feature_count == 0,
        }
        status = "PASS" if all(checks.values()) else "BLOCKED"
        return {
            "schema": ANALYTICS_BOOT_GATE_SCHEMA,
            "owner": "ExecutionGate",
            "status": status,
            "error_code": (
                None if status == "PASS" else ANALYTICS_BOOT_GATE_ERROR
            ),
            "relation_id": relation_id,
            "run_id": run_id,
            "boot_receipt_id": boot_receipt_id,
            "execution_plan_schema": execution_plan.get("schema"),
            "execution_plan_source_schema": execution_plan.get(
                "source_schema"
            ),
            "hard_gate": {
                "name": hard_gate.get("name"),
                "analytics_blocked_until_pass": hard_gate.get(
                    "analytics_blocked_until_pass"
                ),
                "failure_behavior": hard_gate.get(
                    "failure_behavior"
                ),
                "required_steps": required_steps,
            },
            "source_required_step_statuses": source_step_statuses,
            "checks": checks,
            "analytics_allowed": status == "PASS",
            "gate_enforced": True,
            "evaluated_before_feature_registry_load": True,
            "evaluated_before_analytics": True,
            "feature_registry_loaded": False,
            "analytics_started": False,
            "ordered_analytic_execution_performed": False,
        }

    def _prepare_ordered_analytic_execution(
        self,
        *,
        relation_id: str,
        run_id: str,
        execution_plan: dict[str, Any],
        analytics_boot_gate: dict[str, Any],
        feature_registry: dict[str, Any],
    ) -> tuple[dict[str, Any], list[tuple[str, str]]]:
        source_sequence = list(
            execution_plan.get("analytic_sequence") or []
        )
        aliases = dict(
            execution_plan.get("native_stage_aliases") or {}
        )
        native_sequence = [
            aliases.get(stage, stage)
            for stage in source_sequence
        ]

        with self.store.connect() as c:
            run = c.execute(
                """
                SELECT run_id,relation_id,status,boot_receipt_id
                FROM relational_runtime_runs
                WHERE run_id=? AND relation_id=?
                """,
                (run_id, relation_id),
            ).fetchone()
            head = c.execute(
                """
                SELECT relation_id,latest_run_id,
                       latest_boot_receipt_id,status
                FROM relational_runtime_heads
                WHERE relation_id=?
                """,
                (relation_id,),
            ).fetchone()
            analytic_count = int(
                c.execute(
                    """
                    SELECT COUNT(*) FROM relational_stage_results
                    WHERE run_id=? AND phase='analytic'
                    """,
                    (run_id,),
                ).fetchone()[0]
            )

        checks = {
            "execution_plan_loaded": (
                execution_plan.get("status") == "PASS"
                and execution_plan.get("plan_loaded") is True
                and execution_plan.get("native_runtime_compatible")
                is True
            ),
            "execution_plan_source_sequence_matches_recovered": (
                source_sequence
                == EXECUTION_PLAN_ANALYTIC_SEQUENCE
            ),
            "native_aliases_match_contract": (
                aliases == EXECUTION_PLAN_NATIVE_STAGE_ALIASES
            ),
            "mapped_native_sequence_matches_runtime_surface": (
                native_sequence == ANALYTIC_STAGES
            ),
            "source_sequence_has_no_duplicates": (
                len(source_sequence) == len(set(source_sequence))
            ),
            "native_sequence_has_no_duplicates": (
                len(native_sequence) == len(set(native_sequence))
            ),
            "source_stage_count_matches": (
                len(source_sequence)
                == len(EXECUTION_PLAN_ANALYTIC_SEQUENCE)
            ),
            "native_stage_count_matches": (
                len(native_sequence) == len(ANALYTIC_STAGES)
            ),
            "analytics_boot_gate_passed": (
                analytics_boot_gate.get("status") == "PASS"
                and analytics_boot_gate.get("analytics_allowed")
                is True
                and analytics_boot_gate.get("gate_enforced")
                is True
            ),
            "feature_registry_loaded": (
                feature_registry.get("status") == "PASS"
                and feature_registry.get("registry_loaded") is True
            ),
            "run_is_current_and_running": (
                run is not None
                and str(run["status"]) == "RUNNING"
                and str(run["run_id"]) == run_id
            ),
            "runtime_head_gate_passed": (
                head is not None
                and str(head["latest_run_id"] or "") == run_id
                and str(head["status"]) == "ANALYTICS_GATE_PASS"
            ),
            "receipt_coherence_preserved": (
                run is not None
                and head is not None
                and str(run["boot_receipt_id"] or "")
                == str(head["latest_boot_receipt_id"] or "")
                == str(
                    analytics_boot_gate.get(
                        "boot_receipt_id"
                    )
                    or ""
                )
            ),
            "no_analytic_stage_already_persisted": (
                analytic_count == 0
            ),
        }
        status = "READY" if all(checks.values()) else "BLOCKED"
        pairs = list(zip(source_sequence, native_sequence))
        state = {
            "schema": ORDERED_ANALYTIC_EXECUTION_SCHEMA,
            "owner": "Orchestrator",
            "status": status,
            "error_code": (
                None
                if status == "READY"
                else ORDERED_ANALYTIC_EXECUTION_ERROR
            ),
            "relation_id": relation_id,
            "run_id": run_id,
            "execution_plan_schema": execution_plan.get("schema"),
            "execution_plan_source_schema": execution_plan.get(
                "source_schema"
            ),
            "execution_plan_sha256": execution_plan.get(
                "plan_sha256"
            ),
            "execution_plan_is_order_authority": True,
            "execution_plan_loader_performed_execution": False,
            "static_analytic_stages_is_validation_reference": True,
            "source_analytic_sequence": source_sequence,
            "native_analytic_sequence": native_sequence,
            "native_stage_aliases": aliases,
            "stage_pairs": [
                {
                    "ordinal": ordinal,
                    "source_stage": source_stage,
                    "native_stage": native_stage,
                }
                for ordinal, (source_stage, native_stage)
                in enumerate(pairs, start=1)
            ],
            "expected_stage_count": len(pairs),
            "checks": checks,
            "completed_source_stages": [],
            "completed_native_stages": [],
            "stage_statuses": {},
            "last_completed_ordinal": 0,
            "all_stages_executed": False,
            "ordered_execution_complete": False,
            "post_commit_sequence_executed_by_orchestrator": False,
            "legacy_post_commit_loop_outside_orchestrator_scope": True,
            "transactional_prepare_started": False,
        }
        return state, pairs

    def _build_persistence_staged_writes(
        self,
        *,
        relation_id: str,
        run_id: str,
        local_date: str,
        source_horizon: int,
        source_horizon_stamp: dict[str, Any],
        event_register: dict[str, Any],
        heads: dict[str, Any],
        daily_state: dict[str, Any],
        feature_results: dict[str, Any],
        dashboard: dict[str, Any],
        no_data_report: dict[str, Any],
        ordered_analytic_execution: dict[str, Any],
    ) -> dict[str, dict[str, Any]]:
        with self.store.connect() as c:
            temporal_row = c.execute(
                """
                SELECT COUNT(*) AS sample_count,
                       MAX(observed_at) AS newest_observed_at
                FROM relational_temporal_samples
                WHERE relation_id=? AND eligible=1
                """,
                (relation_id,),
            ).fetchone()
        temporal_model = self.temporal_model(relation_id)
        current_timeline = (
            heads.get("canonical_heads", {})
            .get("heads", {})
            .get("current_timeline", {})
        )
        feature_statuses = {
            key: value.get("status")
            for key, value in feature_results.items()
        }
        dashboard_statuses = {
            key: value.get("status")
            for key, value in dashboard.items()
        }
        return {
            "staged_event_ledger": {
                "component": "event_ledger",
                "staged": True,
                "operation": "ACK_PROCESSED_SOURCE_HORIZON",
                "source_horizon_sequence": int(source_horizon),
                "source_horizon": source_horizon_stamp,
                "raw_evidence_mutation": False,
                "source_owner": "MSC Ingest",
            },
            "staged_event_register": {
                "component": "event_register",
                "staged": True,
                "operation": "ADVANCE_PROCESSED_HORIZON",
                "event_register_id": event_register.get(
                    "event_register_id"
                ),
                "local_date": local_date,
                "packet_cursor_sequence": event_register.get(
                    "packet_cursor_sequence"
                ),
                "current_processed_horizon_sequence":
                    event_register.get(
                        "processed_horizon_sequence"
                    ),
                "target_processed_horizon_sequence":
                    int(
                        event_register.get(
                            "packet_cursor_sequence"
                        )
                        or 0
                    ),
            },
            "staged_timeline_index": {
                "component": "timeline_index",
                "staged": True,
                "operation": "ADVANCE_RUNTIME_HORIZON",
                "head_id": current_timeline.get("head_id"),
                "head_kind": current_timeline.get("head_kind"),
                "source_origin": current_timeline.get(
                    "source_origin"
                ),
                "target_horizon_sequence": int(source_horizon),
            },
            "staged_temporal_learning": {
                "component": "temporal_learning",
                "staged": True,
                "operation": "APPEND_OR_REJECT_ELIGIBLE_OBSERVATIONS",
                "eligible_sample_count": int(
                    temporal_row["sample_count"] or 0
                ),
                "newest_eligible_observed_at":
                    temporal_row["newest_observed_at"],
                "target_horizon_observed_at":
                    temporal_row["newest_observed_at"],
                "model": temporal_model,
            },
            "staged_feature_state": {
                "component": "feature_state",
                "staged": True,
                "operation": "PERSIST_FEATURE_OUTPUT_STATE",
                "feature_count": len(feature_results),
                "feature_statuses": feature_statuses,
                "feature_results": feature_results,
            },
            "staged_daily_state": {
                "component": "daily_state",
                "staged": True,
                "operation": "PERSIST_CURRENT_DAY_STATE",
                "daily_state_id": daily_state.get("daily_state_id"),
                "local_date": local_date,
                "daily_state": daily_state,
            },
            "staged_runtime_state": {
                "component": "runtime_state",
                "staged": True,
                "operation": "PERSIST_RUNTIME_HEADS_AND_HORIZONS",
                "relation_id": relation_id,
                "run_id": run_id,
                "local_date": local_date,
                "source_horizon_sequence": int(source_horizon),
                "canonical_heads": heads.get("canonical_heads"),
                "ordered_analytic_execution": {
                    "schema": ordered_analytic_execution.get(
                        "schema"
                    ),
                    "status": ordered_analytic_execution.get(
                        "status"
                    ),
                    "completed_native_stages":
                        ordered_analytic_execution.get(
                            "completed_native_stages"
                        ),
                    "ordered_execution_complete":
                        ordered_analytic_execution.get(
                            "ordered_execution_complete"
                        ),
                },
            },
            "staged_health_state": {
                "component": "health_state",
                "staged": True,
                "operation": "PERSIST_PRECOMMIT_HEALTH_STATE",
                "ordered_analytics_status":
                    ordered_analytic_execution.get("status"),
                "feature_statuses": feature_statuses,
                "dashboard_statuses": dashboard_statuses,
                "no_data_feature_missing_count":
                    no_data_report.get("feature_missing_count"),
                "no_data_dashboard_missing_count":
                    no_data_report.get("dashboard_missing_count"),
                "pending_live_validation_preserved": True,
            },
        }

    def _prepare_persistence_transaction(
        self,
        *,
        relation_id: str,
        run_id: str,
        local_date: str,
        source_horizon: int,
        source_horizon_stamp: dict[str, Any],
        event_register: dict[str, Any],
        heads: dict[str, Any],
        daily_state: dict[str, Any],
        feature_results: dict[str, Any],
        dashboard: dict[str, Any],
        no_data_report: dict[str, Any],
        ordered_analytic_execution: dict[str, Any],
    ) -> dict[str, Any]:
        staged_writes = self._build_persistence_staged_writes(
            relation_id=relation_id,
            run_id=run_id,
            local_date=local_date,
            source_horizon=source_horizon,
            source_horizon_stamp=source_horizon_stamp,
            event_register=event_register,
            heads=heads,
            daily_state=daily_state,
            feature_results=feature_results,
            dashboard=dashboard,
            no_data_report=no_data_report,
            ordered_analytic_execution=ordered_analytic_execution,
        )
        if (
            list(staged_writes) != PERSISTENCE_PREPARE_REQUIRED_INPUTS
            or any(
                not isinstance(staged_writes.get(key), dict)
                or staged_writes[key].get("staged") is not True
                for key in PERSISTENCE_PREPARE_REQUIRED_INPUTS
            )
        ):
            raise RuntimeError(
                PERSISTENCE_PREPARE_ERROR
                + ": required staged write set is incomplete"
            )

        component_hashes = {
            key: hashlib.sha256(
                _json(staged_writes[key]).encode("utf-8")
            ).hexdigest()
            for key in PERSISTENCE_PREPARE_REQUIRED_INPUTS
        }
        prepare_id = "rel-prepare-" + uuid.uuid4().hex
        prepare_core = {
            "schema": PERSISTENCE_PREPARE_SCHEMA,
            "owner": "RuntimePersistenceManager",
            "prepare_id": prepare_id,
            "relation_id": relation_id,
            "run_id": run_id,
            "local_date": local_date,
            "source_horizon_sequence": int(source_horizon),
            "required_inputs": list(
                PERSISTENCE_PREPARE_REQUIRED_INPUTS
            ),
            "staged_writes": staged_writes,
            "component_hashes": component_hashes,
        }
        prepare_sha256 = hashlib.sha256(
            _json(prepare_core).encode("utf-8")
        ).hexdigest()
        metadata = {
            "source_subengine_schema":
                PERSISTENCE_SOURCE_SUBENGINE_SCHEMA,
            "source_writeback_contract":
                PERSISTENCE_SOURCE_WRITEBACK_CONTRACT,
            "source_commit_sequence":
                list(PERSISTENCE_SOURCE_COMMIT_SEQUENCE),
            "sole_runtime_commit_authority_declared": True,
            "sole_runtime_commit_authority_activated": False,
            "legacy_post_commit_path_still_active": True,
            "commit_invariant_validation_performed": False,
            "atomic_commit_or_abort_performed": False,
            "post_commit_readback_performed": False,
            "health_reconciliation_performed": False,
            "commit_receipt_written_by_transaction": False,
        }
        prepared = {
            **prepare_core,
            "status": "PREPARED",
            "prepare_sha256": prepare_sha256,
            "validation_status": "NOT_RUN",
            "commit_decision": "UNDECIDED",
            "commit_applied": False,
            "readback_verified": False,
            "metadata": metadata,
        }
        with self.store.connect() as c:
            c.execute(
                """
                INSERT INTO relational_persistence_prepares(
                    prepare_id,relation_id,run_id,status,
                    staged_writes_json,component_hashes_json,
                    prepare_sha256,validation_status,commit_decision,
                    commit_applied,readback_verified,metadata_json,
                    created_at
                ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)
                """,
                (
                    prepare_id,
                    relation_id,
                    run_id,
                    "PREPARED",
                    _json(staged_writes),
                    _json(component_hashes),
                    prepare_sha256,
                    "NOT_RUN",
                    "UNDECIDED",
                    0,
                    0,
                    _json(metadata),
                    utcnow(),
                ),
            )
        return prepared

    def _validate_persistence_prepare(
        self,
        *,
        persistence_prepare: dict[str, Any],
        feature_registry: dict[str, Any],
    ) -> tuple[dict[str, Any], dict[str, Any]]:
        staged = persistence_prepare.get("staged_writes") or {}
        component_hashes = (
            persistence_prepare.get("component_hashes") or {}
        )
        relation_id = str(
            persistence_prepare.get("relation_id") or ""
        )
        run_id = str(persistence_prepare.get("run_id") or "")
        local_date = str(
            persistence_prepare.get("local_date") or ""
        )
        source_horizon = int(
            persistence_prepare.get("source_horizon_sequence") or 0
        )

        with self.store.connect() as c:
            runtime_head = c.execute(
                """
                SELECT * FROM relational_runtime_heads
                WHERE relation_id=?
                """,
                (relation_id,),
            ).fetchone()
            temporal = c.execute(
                """
                SELECT COUNT(*) AS sample_count,
                       MAX(observed_at) AS newest_observed_at
                FROM relational_temporal_samples
                WHERE relation_id=? AND eligible=1
                """,
                (relation_id,),
            ).fetchone()

        expected_operations = {
            "staged_event_ledger":
                ("event_ledger", "ACK_PROCESSED_SOURCE_HORIZON"),
            "staged_event_register":
                ("event_register", "ADVANCE_PROCESSED_HORIZON"),
            "staged_timeline_index":
                ("timeline_index", "ADVANCE_RUNTIME_HORIZON"),
            "staged_temporal_learning":
                (
                    "temporal_learning",
                    "APPEND_OR_REJECT_ELIGIBLE_OBSERVATIONS",
                ),
            "staged_feature_state":
                ("feature_state", "PERSIST_FEATURE_OUTPUT_STATE"),
            "staged_daily_state":
                ("daily_state", "PERSIST_CURRENT_DAY_STATE"),
            "staged_runtime_state":
                (
                    "runtime_state",
                    "PERSIST_RUNTIME_HEADS_AND_HORIZONS",
                ),
            "staged_health_state":
                ("health_state", "PERSIST_PRECOMMIT_HEALTH_STATE"),
        }
        recomputed_component_hashes = {
            key: hashlib.sha256(
                _json(staged.get(key)).encode("utf-8")
            ).hexdigest()
            for key in PERSISTENCE_PREPARE_REQUIRED_INPUTS
            if key in staged
        }
        prepare_core = {
            "schema": persistence_prepare.get("schema"),
            "owner": persistence_prepare.get("owner"),
            "prepare_id": persistence_prepare.get("prepare_id"),
            "relation_id": relation_id,
            "run_id": run_id,
            "local_date": local_date,
            "source_horizon_sequence": source_horizon,
            "required_inputs":
                persistence_prepare.get("required_inputs"),
            "staged_writes": staged,
            "component_hashes": component_hashes,
        }
        expected_prepare_hash = hashlib.sha256(
            _json(prepare_core).encode("utf-8")
        ).hexdigest()

        event_ledger = staged.get("staged_event_ledger") or {}
        event_register = staged.get("staged_event_register") or {}
        timeline = staged.get("staged_timeline_index") or {}
        temporal_learning = (
            staged.get("staged_temporal_learning") or {}
        )
        feature_state = staged.get("staged_feature_state") or {}
        daily_state = staged.get("staged_daily_state") or {}
        runtime_state = staged.get("staged_runtime_state") or {}
        health_state = staged.get("staged_health_state") or {}

        canonical_heads = runtime_state.get("canonical_heads") or {}
        formal_head = (
            (canonical_heads.get("heads") or {}).get("formal_eod")
            or {}
        )
        formal_head_id = str(
            formal_head.get("head_id") or ""
        )
        durable_formal_head_id = (
            str(runtime_head["formal_eod_close_id"] or "")
            if runtime_head is not None
            else ""
        )
        expected_features = list(
            feature_registry.get("enabled_feature_keys") or []
        )
        feature_statuses = feature_state.get("feature_statuses") or {}
        feature_results = feature_state.get("feature_results") or {}
        temporal_newest = (
            str(temporal["newest_observed_at"] or "")
            if temporal is not None
            else ""
        )
        staged_temporal_target = str(
            temporal_learning.get("target_horizon_observed_at") or ""
        )

        checks = {
            "prepare_schema": (
                persistence_prepare.get("schema")
                == PERSISTENCE_PREPARE_SCHEMA
            ),
            "prepare_owner": (
                persistence_prepare.get("owner")
                == "RuntimePersistenceManager"
            ),
            "prepare_status": (
                persistence_prepare.get("status") == "PREPARED"
                and persistence_prepare.get("validation_status")
                == "NOT_RUN"
                and persistence_prepare.get("commit_decision")
                == "UNDECIDED"
                and persistence_prepare.get("commit_applied")
                is False
                and persistence_prepare.get("readback_verified")
                is False
            ),
            "required_input_set": (
                list(staged)
                == PERSISTENCE_PREPARE_REQUIRED_INPUTS
            ),
            "component_operations": all(
                isinstance(staged.get(key), dict)
                and staged[key].get("staged") is True
                and staged[key].get("component")
                == expected_operations[key][0]
                and staged[key].get("operation")
                == expected_operations[key][1]
                for key in PERSISTENCE_PREPARE_REQUIRED_INPUTS
            ),
            "component_hashes": (
                component_hashes == recomputed_component_hashes
            ),
            "prepare_hash": (
                persistence_prepare.get("prepare_sha256")
                == expected_prepare_hash
            ),
            "runtime_date_matches_local_date": (
                runtime_state.get("local_date") == local_date
                and daily_state.get("local_date") == local_date
                and (
                    (daily_state.get("daily_state") or {}).get(
                        "local_date"
                    )
                    == local_date
                )
                and runtime_head is not None
                and str(runtime_head["local_date"]) == local_date
            ),
            "runtime_formal_head_matches_current_heads": (
                formal_head.get("status") in {"RESOLVED", "NO_HEAD"}
                and formal_head_id == durable_formal_head_id
            ),
            "event_ledger_horizon_covers_processed_source": (
                int(
                    event_ledger.get("source_horizon_sequence")
                    or 0
                )
                >= source_horizon
            ),
            "event_register_horizon_covers_processed_source": (
                int(
                    event_register.get(
                        "target_processed_horizon_sequence"
                    )
                    or 0
                )
                == int(
                    event_register.get(
                        "packet_cursor_sequence"
                    )
                    or 0
                )
                and int(
                    event_register.get(
                        "target_processed_horizon_sequence"
                    )
                    or 0
                )
                >= int(
                    event_register.get(
                        "current_processed_horizon_sequence"
                    )
                    or 0
                )
            ),
            "timeline_horizon_covers_processed_source": (
                int(
                    timeline.get("target_horizon_sequence")
                    or 0
                )
                >= source_horizon
            ),
            "temporal_horizon_covers_newest_eligible_observation": (
                (
                    not temporal_newest
                    and not staged_temporal_target
                    and int(
                        temporal_learning.get(
                            "eligible_sample_count"
                        )
                        or 0
                    )
                    == 0
                )
                or (
                    bool(temporal_newest)
                    and staged_temporal_target >= temporal_newest
                    and str(
                        temporal_learning.get(
                            "newest_eligible_observed_at"
                        )
                        or ""
                    )
                    == temporal_newest
                    and int(
                        temporal_learning.get(
                            "eligible_sample_count"
                        )
                        or 0
                    )
                    == int(
                        temporal["sample_count"] or 0
                    )
                )
            ),
            "runtime_state_schema_coherence": (
                canonical_heads.get("schema")
                == CURRENT_HEADS_SCHEMA
                and (
                    runtime_state.get(
                        "ordered_analytic_execution"
                    )
                    or {}
                ).get("schema")
                == ORDERED_ANALYTIC_EXECUTION_SCHEMA
                and (
                    runtime_state.get(
                        "ordered_analytic_execution"
                    )
                    or {}
                ).get("status")
                == "PASS"
                and (
                    runtime_state.get(
                        "ordered_analytic_execution"
                    )
                    or {}
                ).get("ordered_execution_complete")
                is True
            ),
            "feature_registry_schema_coherence": (
                feature_registry.get("schema")
                == FEATURE_REGISTRY_SCHEMA
                and feature_registry.get("status") == "PASS"
                and feature_registry.get(
                    "registry_is_dispatch_authority"
                )
                is True
            ),
            "feature_outputs_complete": (
                int(feature_state.get("feature_count") or 0)
                == len(expected_features)
                and list(feature_results) == expected_features
                and list(feature_statuses) == expected_features
                and all(
                    str(feature_statuses.get(key) or "")
                    in ALLOWED_STAGE_STATUSES
                    and isinstance(feature_results.get(key), dict)
                    and feature_results[key].get("status")
                    == feature_statuses.get(key)
                    and (
                        feature_results[key].get("output") or {}
                    ).get("missing_data_status", {}).get("schema")
                    == NO_DATA_STATUS_SCHEMA
                    for key in expected_features
                )
            ),
            "feature_output_status_not_silent": (
                set(feature_results) == set(expected_features)
                and all(
                    str(feature_statuses.get(key) or "").strip()
                    for key in expected_features
                )
            ),
            "health_stage_preserves_live_validation_boundary": (
                health_state.get(
                    "pending_live_validation_preserved"
                )
                is True
            ),
        }

        date_horizon_check_names = {
            "runtime_date_matches_local_date",
            "runtime_formal_head_matches_current_heads",
            "event_ledger_horizon_covers_processed_source",
            "event_register_horizon_covers_processed_source",
            "timeline_horizon_covers_processed_source",
            "temporal_horizon_covers_newest_eligible_observation",
        }
        failures = [
            name for name, value in checks.items() if not value
        ]
        source_errors = []
        if any(
            name in date_horizon_check_names
            for name in failures
        ):
            source_errors.append(
                PERSISTENCE_SOURCE_WRITEBACK_MISMATCH
            )
        status = "PASS" if not failures else "BLOCKED"
        validation_id = "rel-validate-" + uuid.uuid4().hex
        validation_core = {
            "schema": PERSISTENCE_VALIDATION_SCHEMA,
            "owner": "RuntimePersistenceManager",
            "validation_id": validation_id,
            "prepare_id": persistence_prepare.get("prepare_id"),
            "relation_id": relation_id,
            "run_id": run_id,
            "status": status,
            "checks": checks,
            "failures": failures,
            "source_errors": source_errors,
        }
        validation_sha256 = hashlib.sha256(
            _json(validation_core).encode("utf-8")
        ).hexdigest()
        metadata = {
            "source_writeback_contract":
                PERSISTENCE_SOURCE_WRITEBACK_CONTRACT,
            "source_validation_step":
                "VALIDATE_DATES_HORIZONS_FEATURE_OUTPUTS",
            "source_writeback_mismatch_error":
                PERSISTENCE_SOURCE_WRITEBACK_MISMATCH,
            "health_reconciliation_error_deferred":
                "GE2-STATE-RECONCILE-001",
            "receipt_coherence_error_deferred":
                "GE2-RECEIPT-COHERENCE-001",
            "health_reconciliation_deferred_to_transaction_61":
                True,
            "receipt_coherence_deferred_to_transaction_62":
                True,
            "atomic_commit_or_abort_performed": False,
            "post_commit_readback_performed": False,
            "staged_writes_applied": False,
        }
        validation = {
            **validation_core,
            "validation_sha256": validation_sha256,
            "metadata": metadata,
            "commit_decision": "UNDECIDED",
            "commit_applied": False,
            "readback_verified": False,
        }

        updated_prepare = dict(persistence_prepare)
        updated_prepare["status"] = (
            "VALIDATED" if status == "PASS"
            else "VALIDATION_BLOCKED"
        )
        updated_prepare["validation_status"] = status
        updated_prepare["commit_decision"] = "UNDECIDED"
        updated_prepare["commit_applied"] = False
        updated_prepare["readback_verified"] = False
        updated_metadata = dict(
            persistence_prepare.get("metadata") or {}
        )
        updated_metadata[
            "commit_invariant_validation_performed"
        ] = True
        updated_metadata["validation_id"] = validation_id
        updated_metadata[
            "validation_sha256"
        ] = validation_sha256
        updated_metadata[
            "validation_source_errors"
        ] = source_errors
        updated_prepare["metadata"] = updated_metadata

        with self.store.connect() as c:
            c.execute(
                """
                INSERT INTO relational_persistence_validations(
                    validation_id,prepare_id,relation_id,run_id,status,
                    checks_json,failures_json,validation_sha256,
                    metadata_json,created_at
                ) VALUES(?,?,?,?,?,?,?,?,?,?)
                """,
                (
                    validation_id,
                    str(
                        persistence_prepare.get("prepare_id") or ""
                    ),
                    relation_id,
                    run_id,
                    status,
                    _json(checks),
                    _json({
                        "failures": failures,
                        "source_errors": source_errors,
                    }),
                    validation_sha256,
                    _json(metadata),
                    utcnow(),
                ),
            )
            c.execute(
                """
                UPDATE relational_persistence_prepares
                SET status=?,validation_status=?,metadata_json=?
                WHERE prepare_id=? AND relation_id=? AND run_id=?
                """,
                (
                    updated_prepare["status"],
                    status,
                    _json(updated_metadata),
                    str(
                        persistence_prepare.get("prepare_id") or ""
                    ),
                    relation_id,
                    run_id,
                ),
            )
        return updated_prepare, validation

    def _upsert_committed_component_state(
        self,
        connection: Any,
        *,
        relation_id: str,
        run_id: str,
        transaction_id: str,
        component_key: str,
        component_sha256: str,
        state: dict[str, Any],
    ) -> None:
        connection.execute(
            """
            INSERT INTO relational_committed_component_state(
                relation_id,component_key,run_id,transaction_id,
                component_sha256,state_json,updated_at
            ) VALUES(?,?,?,?,?,?,?)
            ON CONFLICT(relation_id,component_key) DO UPDATE SET
                run_id=excluded.run_id,
                transaction_id=excluded.transaction_id,
                component_sha256=excluded.component_sha256,
                state_json=excluded.state_json,
                updated_at=excluded.updated_at
            """,
            (
                relation_id,
                component_key,
                run_id,
                transaction_id,
                component_sha256,
                _json(state),
                utcnow(),
            ),
        )

    def _persistence_idempotency_key(
        self,
        *,
        relation_id: str,
        run_id: str,
        prepare_id: str,
        prepare_sha256: str,
    ) -> str:
        payload = {
            "schema": PERSISTENCE_RETRY_SCHEMA,
            "relation_id": relation_id,
            "run_id": run_id,
            "prepare_id": prepare_id,
            "prepare_sha256": prepare_sha256,
        }
        return hashlib.sha256(
            _json(payload).encode("utf-8")
        ).hexdigest()

    def _register_persistence_idempotency(
        self,
        *,
        relation_id: str,
        run_id: str,
        prepare_id: str,
        transaction_id: str,
        durable_decision: str,
        transaction_sha256: str,
        prepare_sha256: str,
    ) -> str:
        idempotency_key = self._persistence_idempotency_key(
            relation_id=relation_id,
            run_id=run_id,
            prepare_id=prepare_id,
            prepare_sha256=prepare_sha256,
        )
        with self.store.connect() as c:
            c.execute(
                """
                INSERT INTO relational_persistence_idempotency(
                    idempotency_key,relation_id,run_id,prepare_id,
                    transaction_id,durable_decision,
                    transaction_sha256,created_at
                ) VALUES(?,?,?,?,?,?,?,?)
                """,
                (
                    idempotency_key,
                    relation_id,
                    run_id,
                    prepare_id,
                    transaction_id,
                    durable_decision,
                    transaction_sha256,
                    utcnow(),
                ),
            )
        return idempotency_key

    def retry_persistence(
        self,
        *,
        run_id: str,
        idempotency_key: str,
    ) -> dict[str, Any]:
        run_id = str(run_id or "").strip()
        idempotency_key = str(idempotency_key or "").strip()
        if not run_id or not idempotency_key:
            raise RuntimeError(
                PERSISTENCE_RETRY_ERROR
                + ": run_id and idempotency_key are required"
            )

        with self.store.connect() as c:
            run = c.execute(
                """
                SELECT * FROM relational_runtime_runs
                WHERE run_id=?
                """,
                (run_id,),
            ).fetchone()
            registry = c.execute(
                """
                SELECT * FROM relational_persistence_idempotency
                WHERE idempotency_key=? AND run_id=?
                """,
                (idempotency_key, run_id),
            ).fetchone()
            existing_retry = c.execute(
                """
                SELECT * FROM relational_persistence_retries
                WHERE idempotency_key=? AND run_id=?
                """,
                (idempotency_key, run_id),
            ).fetchone()

            if run is None or registry is None:
                raise RuntimeError(
                    PERSISTENCE_RETRY_ERROR
                    + ": idempotency key does not resolve to the run"
                )

            if existing_retry is not None:
                stored_result = _decode(
                    existing_retry["result_json"],
                    {},
                )
                stored_core = dict(stored_result)
                stored_hash = stored_core.pop(
                    "result_sha256", None
                )
                expected_hash = hashlib.sha256(
                    _json(stored_core).encode("utf-8")
                ).hexdigest()
                if (
                    stored_hash != expected_hash
                    or str(existing_retry["result_sha256"])
                    != expected_hash
                ):
                    raise RuntimeError(
                        PERSISTENCE_RETRY_ERROR
                        + ": persisted retry result hash mismatch"
                    )
                return stored_result

            transaction = c.execute(
                """
                SELECT * FROM relational_persistence_transactions
                WHERE transaction_id=? AND run_id=? AND relation_id=?
                """,
                (
                    str(registry["transaction_id"]),
                    run_id,
                    str(registry["relation_id"]),
                ),
            ).fetchone()
            if transaction is None:
                raise RuntimeError(
                    PERSISTENCE_RETRY_ERROR
                    + ": durable transaction decision is missing"
                )

            journal_rows = c.execute(
                """
                SELECT sequence,record_type,receipt_id,
                       transaction_id,status,record_json,
                       previous_entry_sha256,entry_sha256
                FROM relational_persistence_journal
                WHERE run_id=? AND relation_id=?
                ORDER BY sequence
                """,
                (run_id, str(registry["relation_id"])),
            ).fetchall()
            transaction_count = c.execute(
                """
                SELECT COUNT(*)
                FROM relational_persistence_transactions
                WHERE run_id=? OR prepare_id=?
                """,
                (run_id, str(registry["prepare_id"])),
            ).fetchone()[0]
            committed_for_transaction = c.execute(
                """
                SELECT COUNT(*)
                FROM relational_committed_component_state
                WHERE relation_id=? AND transaction_id=?
                """,
                (
                    str(registry["relation_id"]),
                    str(registry["transaction_id"]),
                ),
            ).fetchone()[0]

            transaction_core = {
                "schema": PERSISTENCE_TRANSACTION_SCHEMA,
                "owner": "RuntimePersistenceManager",
                "transaction_id":
                    str(transaction["transaction_id"]),
                "prepare_id": str(transaction["prepare_id"]),
                "validation_id":
                    str(transaction["validation_id"]),
                "relation_id": str(transaction["relation_id"]),
                "run_id": str(transaction["run_id"]),
                "decision": str(transaction["decision"]),
                "status": str(transaction["status"]),
                "prepare_sha256":
                    str(transaction["prepare_sha256"]),
                "validation_sha256":
                    str(transaction["validation_sha256"]),
                "component_hashes": _decode(
                    transaction["component_hashes_json"], {}
                ),
                "applied_components": _decode(
                    transaction["applied_components_json"], []
                ),
                "before_state": _decode(
                    transaction["before_state_json"], {}
                ),
                "after_state": _decode(
                    transaction["after_state_json"], {}
                ),
                "error_code": transaction["error_code"],
            }
            expected_transaction_hash = hashlib.sha256(
                _json(transaction_core).encode("utf-8")
            ).hexdigest()
            durable_decision = str(transaction["decision"])
            if (
                durable_decision not in {"COMMIT", "ABORT"}
                or str(registry["durable_decision"])
                != durable_decision
                or str(registry["transaction_sha256"])
                != expected_transaction_hash
                or str(transaction["transaction_sha256"])
                != expected_transaction_hash
                or int(transaction_count) != 1
            ):
                raise RuntimeError(
                    PERSISTENCE_RETRY_ERROR
                    + ": durable transaction decision is incoherent"
                )

            journal_entries = [
                {
                    "sequence": int(row["sequence"]),
                    "record_type": str(row["record_type"]),
                    "receipt_id": str(row["receipt_id"] or ""),
                    "transaction_id":
                        str(row["transaction_id"] or ""),
                    "status": str(row["status"]),
                    "record": _decode(row["record_json"], {}),
                    "previous_entry_sha256": (
                        str(row["previous_entry_sha256"])
                        if row["previous_entry_sha256"]
                        is not None
                        else None
                    ),
                    "entry_sha256": str(row["entry_sha256"]),
                }
                for row in journal_rows
            ]
            journal_transaction_match = all(
                entry["transaction_id"]
                == str(transaction["transaction_id"])
                for entry in journal_entries
            )
            journal_commit_receipts = [
                entry for entry in journal_entries
                if entry["record_type"] == "COMMIT_RECEIPT"
            ]
            journal_readbacks = [
                entry for entry in journal_entries
                if entry["record_type"]
                == "READBACK_VERIFICATION"
            ]

            if durable_decision == "COMMIT":
                applied_components = _decode(
                    transaction["applied_components_json"], []
                )
                if (
                    str(transaction["status"]) != "COMMITTED"
                    or transaction["error_code"] is not None
                    or applied_components
                    != PERSISTENCE_PREPARE_REQUIRED_INPUTS
                ):
                    raise RuntimeError(
                        PERSISTENCE_RETRY_ERROR
                        + ": committed retry target is not durable"
                    )
                outcome = (
                    "IDEMPOTENT_COMMIT_REPLAY_COMPLETE"
                    if str(run["status"]) == "PASS"
                    and len(journal_entries) == 2
                    and len(journal_commit_receipts) == 1
                    and len(journal_readbacks) == 1
                    and journal_transaction_match
                    else "IDEMPOTENT_COMMIT_REPLAY_RECOVERY_PENDING"
                )
            else:
                if (
                    str(transaction["status"]) != "ABORTED"
                    or transaction["error_code"]
                    != PERSISTENCE_TRANSACTION_ERROR
                    or _decode(
                        transaction["applied_components_json"], []
                    )
                    != []
                ):
                    raise RuntimeError(
                        PERSISTENCE_RETRY_ERROR
                        + ": aborted retry target is incoherent"
                    )
                outcome = "IDEMPOTENT_ABORT_REPLAY"

            retry_id = "rel-persist-retry-" + uuid.uuid4().hex
            result_core = {
                "schema": PERSISTENCE_RETRY_SCHEMA,
                "owner": "Recovery",
                "retry_id": retry_id,
                "idempotency_key": idempotency_key,
                "relation_id": str(registry["relation_id"]),
                "run_id": run_id,
                "prepare_id": str(registry["prepare_id"]),
                "transaction_id":
                    str(registry["transaction_id"]),
                "durable_decision": durable_decision,
                "outcome": outcome,
                "transaction_reapplied": False,
                "component_mutation_applied": False,
                "participant_notifications_replayed": False,
                "transaction_rows_added": 0,
                "journal_entries_added": 0,
                "journal_entry_count_observed":
                    len(journal_entries),
                "journal_transaction_match":
                    journal_transaction_match,
                "committed_components_currently_bound":
                    int(committed_for_transaction),
                "crash_recovery_completed": False,
                "crash_recovery_owner": "transaction 65",
            }
            result_sha256 = hashlib.sha256(
                _json(result_core).encode("utf-8")
            ).hexdigest()
            result = {
                **result_core,
                "result_sha256": result_sha256,
            }
            c.execute(
                """
                INSERT INTO relational_persistence_retries(
                    idempotency_key,retry_id,relation_id,run_id,
                    transaction_id,durable_decision,outcome,
                    result_json,result_sha256,created_at
                ) VALUES(?,?,?,?,?,?,?,?,?,?)
                """,
                (
                    idempotency_key,
                    retry_id,
                    str(registry["relation_id"]),
                    run_id,
                    str(registry["transaction_id"]),
                    durable_decision,
                    outcome,
                    _json(result),
                    result_sha256,
                    utcnow(),
                ),
            )
        return result

    def _persistence_recovery_state(
        self,
        *,
        run_id: str,
        idempotency_key: str,
    ) -> dict[str, Any]:
        with self.store.connect() as c:
            run = c.execute(
                """
                SELECT * FROM relational_runtime_runs
                WHERE run_id=?
                """,
                (run_id,),
            ).fetchone()
            identity = c.execute(
                """
                SELECT * FROM relational_persistence_idempotency
                WHERE run_id=? AND idempotency_key=?
                """,
                (run_id, idempotency_key),
            ).fetchone()
            existing_recovery = c.execute(
                """
                SELECT * FROM relational_persistence_recoveries
                WHERE run_id=? AND idempotency_key=?
                """,
                (run_id, idempotency_key),
            ).fetchone()
            if run is None or identity is None:
                raise RuntimeError(
                    PERSISTENCE_RECOVERY_ERROR
                    + ": durable recovery identity is missing"
                )
            transaction = c.execute(
                """
                SELECT * FROM relational_persistence_transactions
                WHERE run_id=? AND transaction_id=?
                """,
                (run_id, str(identity["transaction_id"])),
            ).fetchone()
            if transaction is None:
                raise RuntimeError(
                    PERSISTENCE_RECOVERY_ERROR
                    + ": durable COMMIT/ABORT decision is missing"
                )
            prepare = c.execute(
                """
                SELECT * FROM relational_persistence_prepares
                WHERE run_id=? AND prepare_id=?
                """,
                (run_id, str(transaction["prepare_id"])),
            ).fetchone()
            validation = c.execute(
                """
                SELECT * FROM relational_persistence_validations
                WHERE run_id=? AND validation_id=?
                """,
                (run_id, str(transaction["validation_id"])),
            ).fetchone()
            readback = c.execute(
                """
                SELECT * FROM relational_persistence_readbacks
                WHERE run_id=?
                """,
                (run_id,),
            ).fetchone()
            health = c.execute(
                """
                SELECT * FROM relational_health_reconciliations
                WHERE run_id=?
                """,
                (run_id,),
            ).fetchone()
            coherence = c.execute(
                """
                SELECT * FROM relational_receipt_coherences
                WHERE run_id=?
                """,
                (run_id,),
            ).fetchone()
            receipt = c.execute(
                """
                SELECT * FROM relational_runtime_receipts
                WHERE run_id=? AND receipt_kind='WRITEBACK'
                ORDER BY created_at DESC LIMIT 1
                """,
                (run_id,),
            ).fetchone()
            journal = c.execute(
                """
                SELECT * FROM relational_persistence_journal
                WHERE run_id=?
                ORDER BY sequence
                """,
                (run_id,),
            ).fetchall()
            feature_count = c.execute(
                """
                SELECT COUNT(*) FROM relational_feature_results
                WHERE run_id=?
                """,
                (run_id,),
            ).fetchone()[0]
            dashboard_rows = c.execute(
                """
                SELECT section_key FROM relational_dashboard_audit
                WHERE run_id=?
                """,
                (run_id,),
            ).fetchall()

        return {
            "run": run,
            "identity": identity,
            "existing_recovery": existing_recovery,
            "transaction": transaction,
            "prepare": prepare,
            "validation": validation,
            "readback": readback,
            "health": health,
            "coherence": coherence,
            "receipt": receipt,
            "journal": journal,
            "feature_count": int(feature_count),
            "dashboard_sections": {
                str(row["section_key"]) for row in dashboard_rows
            },
        }

    def _recovery_transaction_objects(
        self,
        state: dict[str, Any],
    ) -> tuple[dict[str, Any], dict[str, Any], dict[str, Any]]:
        run = state["run"]
        prepare = state["prepare"]
        validation = state["validation"]
        transaction = state["transaction"]
        if prepare is None or validation is None:
            raise RuntimeError(
                PERSISTENCE_RECOVERY_ERROR
                + ": durable PREPARE/validation state is missing"
            )
        validation_failures = _decode(
            validation["failures_json"], {}
        )
        if not isinstance(validation_failures, dict):
            validation_failures = {
                "failures": validation_failures,
                "source_errors": [],
            }
        prepare_obj = {
            "schema": PERSISTENCE_PREPARE_SCHEMA,
            "owner": "RuntimePersistenceManager",
            "prepare_id": str(prepare["prepare_id"]),
            "relation_id": str(prepare["relation_id"]),
            "run_id": str(prepare["run_id"]),
            "local_date": str(run["local_date"]),
            "source_horizon_sequence": int(
                run["source_horizon_sequence"]
            ),
            "required_inputs": list(
                PERSISTENCE_PREPARE_REQUIRED_INPUTS
            ),
            "staged_writes": _decode(
                prepare["staged_writes_json"], {}
            ),
            "component_hashes": _decode(
                prepare["component_hashes_json"], {}
            ),
            "prepare_sha256": str(prepare["prepare_sha256"]),
            "status": str(prepare["status"]),
            "validation_status":
                str(prepare["validation_status"]),
            "commit_decision": str(prepare["commit_decision"]),
            "commit_applied": bool(prepare["commit_applied"]),
            "readback_verified":
                bool(prepare["readback_verified"]),
            "metadata": _decode(prepare["metadata_json"], {}),
        }
        validation_obj = {
            "schema": PERSISTENCE_VALIDATION_SCHEMA,
            "owner": "RuntimePersistenceManager",
            "validation_id": str(validation["validation_id"]),
            "prepare_id": str(validation["prepare_id"]),
            "relation_id": str(validation["relation_id"]),
            "run_id": str(validation["run_id"]),
            "status": str(validation["status"]),
            "checks": _decode(validation["checks_json"], {}),
            "failures": list(
                validation_failures.get("failures") or []
            ),
            "source_errors": list(
                validation_failures.get("source_errors") or []
            ),
            "validation_sha256":
                str(validation["validation_sha256"]),
            "commit_decision": str(transaction["decision"]),
            "commit_applied":
                str(transaction["decision"]) == "COMMIT",
            "readback_verified": bool(
                state["readback"] is not None
                and str(state["readback"]["status"]) == "PASS"
            ),
            "metadata": _decode(
                validation["metadata_json"], {}
            ),
        }
        transaction_obj = {
            "schema": PERSISTENCE_TRANSACTION_SCHEMA,
            "owner": "RuntimePersistenceManager",
            "transaction_id": str(
                transaction["transaction_id"]
            ),
            "prepare_id": str(transaction["prepare_id"]),
            "validation_id": str(
                transaction["validation_id"]
            ),
            "relation_id": str(transaction["relation_id"]),
            "run_id": str(transaction["run_id"]),
            "decision": str(transaction["decision"]),
            "status": str(transaction["status"]),
            "prepare_sha256": str(
                transaction["prepare_sha256"]
            ),
            "validation_sha256": str(
                transaction["validation_sha256"]
            ),
            "component_hashes": _decode(
                transaction["component_hashes_json"], {}
            ),
            "applied_components": _decode(
                transaction["applied_components_json"], []
            ),
            "before_state": _decode(
                transaction["before_state_json"], {}
            ),
            "after_state": _decode(
                transaction["after_state_json"], {}
            ),
            "error_code": transaction["error_code"],
            "transaction_sha256": str(
                transaction["transaction_sha256"]
            ),
            "commit_applied":
                str(transaction["decision"]) == "COMMIT",
            "readback_verified": bool(
                state["readback"] is not None
                and str(state["readback"]["status"]) == "PASS"
            ),
            "idempotency_key": str(
                state["identity"]["idempotency_key"]
            ),
            "retry_schema": PERSISTENCE_RETRY_SCHEMA,
            "metadata": _decode(
                transaction["metadata_json"], {}
            ),
        }
        return prepare_obj, validation_obj, transaction_obj

    def _recovery_readback_object(
        self,
        row: Any,
    ) -> dict[str, Any]:
        return {
            "schema": PERSISTENCE_READBACK_SCHEMA,
            "owner": "RuntimePersistenceManager",
            "readback_id": str(row["readback_id"]),
            "transaction_id": str(row["transaction_id"]),
            "prepare_id": str(row["prepare_id"]),
            "validation_id": str(row["validation_id"]),
            "relation_id": str(row["relation_id"]),
            "run_id": str(row["run_id"]),
            "status": str(row["status"]),
            "checks": _decode(row["checks_json"], {}),
            "failures": _decode(row["failures_json"], []),
            "source_errors": _decode(
                row["source_errors_json"], []
            ),
            "component_hashes": _decode(
                row["component_hashes_json"], {}
            ),
            "readback_sha256": str(row["readback_sha256"]),
            "readback_verified": str(row["status"]) == "PASS",
            "metadata": _decode(row["metadata_json"], {}),
        }

    def _recovery_health_object(
        self,
        row: Any,
    ) -> dict[str, Any]:
        return {
            "schema": HEALTH_RECONCILIATION_SCHEMA,
            "owner": "HealthReconciler",
            "reconciliation_id":
                str(row["reconciliation_id"]),
            "readback_id": str(row["readback_id"]),
            "transaction_id": str(row["transaction_id"]),
            "relation_id": str(row["relation_id"]),
            "run_id": str(row["run_id"]),
            "status": str(row["status"]),
            "component_statuses": _decode(
                row["component_statuses_json"], {}
            ),
            "pending_live_validation": _decode(
                row["pending_live_validation_json"], {}
            ),
            "checks": _decode(row["checks_json"], {}),
            "failures": _decode(row["failures_json"], []),
            "error_code": row["error_code"],
            "reconciliation_sha256":
                str(row["reconciliation_sha256"]),
            "health_reconciled": str(row["status"]) == "PASS",
            "metadata": _decode(row["metadata_json"], {}),
        }

    def _recovery_coherence_object(
        self,
        row: Any,
    ) -> dict[str, Any]:
        return {
            "schema": RECEIPT_COHERENCE_SCHEMA,
            "owner": "ReceiptReconciler",
            "coherence_id": str(row["coherence_id"]),
            "receipt_id": str(row["receipt_id"]),
            "relation_id": str(row["relation_id"]),
            "run_id": str(row["run_id"]),
            "status": str(row["status"]),
            "runtime_latest_verified_receipt": str(
                row["runtime_latest_verified_receipt"] or ""
            ),
            "writeback_latest_commit_receipt_id": str(
                row["writeback_latest_commit_receipt_id"] or ""
            ),
            "checks": _decode(row["checks_json"], {}),
            "failures": _decode(row["failures_json"], []),
            "error_code": row["error_code"],
            "coherence_sha256": str(row["coherence_sha256"]),
            "coherent": str(row["status"]) == "PASS",
            "metadata": _decode(row["metadata_json"], {}),
        }

    def _recovery_ensure_stage(
        self,
        *,
        run_id: str,
        ordinal: int,
        stage: str,
        status: str,
        detail: dict[str, Any],
    ) -> None:
        with self.store.connect() as c:
            existing = c.execute(
                """
                SELECT 1 FROM relational_stage_results
                WHERE run_id=? AND phase='post_commit' AND stage=?
                """,
                (run_id, stage),
            ).fetchone()
            if existing is None:
                c.execute(
                    """
                    INSERT INTO relational_stage_results(
                        run_id,phase,ordinal,stage,status,
                        detail_json,created_at
                    ) VALUES(?,?,?,?,?,?,?)
                    """,
                    (
                        run_id,
                        "post_commit",
                        ordinal,
                        stage,
                        status,
                        _json(detail),
                        utcnow(),
                    ),
                )
            else:
                c.execute(
                    """
                    UPDATE relational_stage_results
                    SET ordinal=?,status=?,detail_json=?,created_at=?
                    WHERE run_id=? AND phase='post_commit' AND stage=?
                    """,
                    (
                        ordinal,
                        status,
                        _json(detail),
                        utcnow(),
                        run_id,
                        stage,
                    ),
                )

    def _recovery_journal_state(
        self,
        *,
        relation_id: str,
        run_id: str,
        receipt_id: str,
        transaction_id: str,
    ) -> dict[str, Any]:
        with self.store.connect() as c:
            rows = c.execute(
                """
                SELECT * FROM relational_persistence_journal
                WHERE run_id=? AND relation_id=?
                ORDER BY sequence
                """,
                (run_id, relation_id),
            ).fetchall()
        entries = [
            {
                "schema": PERSISTENCE_JOURNAL_SCHEMA,
                "owner": "Journal",
                "entry_id": str(row["entry_id"]),
                "relation_id": str(row["relation_id"]),
                "run_id": str(row["run_id"]),
                "sequence": int(row["sequence"]),
                "record_type": str(row["record_type"]),
                "receipt_id": str(row["receipt_id"] or ""),
                "transaction_id":
                    str(row["transaction_id"] or ""),
                "status": str(row["status"]),
                "record": _decode(row["record_json"], {}),
                "previous_entry_sha256": (
                    str(row["previous_entry_sha256"])
                    if row["previous_entry_sha256"] is not None
                    else None
                ),
                "entry_sha256": str(row["entry_sha256"]),
                "created_at": str(row["created_at"]),
            }
            for row in rows
        ]
        return {
            "schema": PERSISTENCE_JOURNAL_SCHEMA,
            "owner": "Journal",
            "status": "PASS",
            "relation_id": relation_id,
            "run_id": run_id,
            "receipt_id": receipt_id,
            "transaction_id": transaction_id,
            "append_only": True,
            "record_types": [
                "COMMIT_RECEIPT",
                "READBACK_VERIFICATION",
            ],
            "entries": entries,
            "entry_count": len(entries),
            "latest_sequence": (
                entries[-1]["sequence"] if entries else 0
            ),
            "latest_entry_sha256": (
                entries[-1]["entry_sha256"] if entries else None
            ),
            "source_log": "GE_Persistence_Journal.jsonl",
            "source_write_receipt_error":
                PERSISTENCE_JOURNAL_SOURCE_ERROR,
            "retry_semantics_activated": True,
            "retry_semantics_owner": "Recovery",
        }

    def recover_persistence(
        self,
        *,
        run_id: str,
        idempotency_key: str,
    ) -> dict[str, Any]:
        run_id = str(run_id or "").strip()
        idempotency_key = str(idempotency_key or "").strip()
        if not run_id or not idempotency_key:
            raise RuntimeError(
                PERSISTENCE_RECOVERY_ERROR
                + ": run_id and idempotency_key are required"
            )
        state = self._persistence_recovery_state(
            run_id=run_id,
            idempotency_key=idempotency_key,
        )
        if state["existing_recovery"] is not None:
            stored = _decode(
                state["existing_recovery"]["result_json"], {}
            )
            core = dict(stored)
            stored_hash = core.pop("result_sha256", None)
            expected_hash = hashlib.sha256(
                _json(core).encode("utf-8")
            ).hexdigest()
            if (
                stored_hash != expected_hash
                or str(
                    state["existing_recovery"]["result_sha256"]
                )
                != expected_hash
            ):
                raise RuntimeError(
                    PERSISTENCE_RECOVERY_ERROR
                    + ": persisted recovery result hash mismatch"
                )
            return stored

        run = state["run"]
        identity = state["identity"]
        transaction = state["transaction"]
        relation_id = str(run["relation_id"])
        decision = str(transaction["decision"])
        if (
            decision not in {"COMMIT", "ABORT"}
            or str(identity["durable_decision"]) != decision
            or str(identity["transaction_sha256"])
            != str(transaction["transaction_sha256"])
        ):
            raise RuntimeError(
                PERSISTENCE_RECOVERY_ERROR
                + ": durable COMMIT/ABORT decision is incoherent"
            )

        recovery_id = "rel-persist-recovery-" + uuid.uuid4().hex
        recovery_steps: list[str] = []

        if decision == "ABORT":
            if (
                str(transaction["status"]) != "ABORTED"
                or _decode(
                    transaction["applied_components_json"], []
                )
                != []
            ):
                raise RuntimeError(
                    PERSISTENCE_RECOVERY_ERROR
                    + ": ABORT decision has applied participants"
                )
            with self.store.connect() as c:
                c.execute(
                    """
                    UPDATE relational_runtime_runs
                    SET status='FAIL',error_code=?,completed_at=?
                    WHERE run_id=? AND relation_id=?
                    """,
                    (
                        PERSISTENCE_TRANSACTION_ERROR,
                        utcnow(),
                        run_id,
                        relation_id,
                    ),
                )
                c.execute(
                    """
                    UPDATE relational_runtime_heads
                    SET status='PERSISTENCE_ABORTED',updated_at=?
                    WHERE relation_id=? AND latest_run_id=?
                    """,
                    (utcnow(), relation_id, run_id),
                )
            recovery_steps.append(
                "FINALIZE_DURABLE_ABORT_WITHOUT_PARTICIPANT_APPLY"
            )
            outcome = "CRASH_RECOVERY_ABORT_COMPLETED"
            final_run_status = "FAIL"
            final_head_status = "PERSISTENCE_ABORTED"
        else:
            with self.store.connect() as c:
                c.execute(
                    """
                    UPDATE relational_runtime_runs
                    SET status='RUNNING',error_code=NULL,
                        completed_at=NULL
                    WHERE run_id=? AND relation_id=?
                    """,
                    (run_id, relation_id),
                )
            (
                persistence_prepare,
                persistence_validation,
                persistence_transaction,
            ) = self._recovery_transaction_objects(state)
            run_metadata = _decode(run["metadata_json"], {})

            if state["readback"] is None:
                (
                    persistence_prepare,
                    persistence_validation,
                    persistence_transaction,
                    persistence_readback,
                ) = self._verify_persistence_readback(
                    persistence_prepare=persistence_prepare,
                    persistence_validation=persistence_validation,
                    persistence_transaction=persistence_transaction,
                )
                recovery_steps.append("READBACK_VERIFY")
            else:
                persistence_readback = (
                    self._recovery_readback_object(
                        state["readback"]
                    )
                )
            if persistence_readback["status"] != "PASS":
                raise RuntimeError(
                    PERSISTENCE_RECOVERY_ERROR
                    + ": recovery readback did not verify"
                )
            self._recovery_ensure_stage(
                run_id=run_id,
                ordinal=9,
                stage="READBACK_VERIFY_ALL",
                status="PASS",
                detail=persistence_readback,
            )

            refreshed = self._persistence_recovery_state(
                run_id=run_id,
                idempotency_key=idempotency_key,
            )
            if refreshed["health"] is None:
                health_reconciliation = (
                    self._reconcile_post_commit_health(
                        persistence_readback=persistence_readback,
                        persistence_transaction=persistence_transaction,
                    )
                )
                recovery_steps.append("RECONCILE_HEALTH")
            else:
                health_reconciliation = (
                    self._recovery_health_object(
                        refreshed["health"]
                    )
                )
            if health_reconciliation["status"] != "PASS":
                raise RuntimeError(
                    PERSISTENCE_RECOVERY_ERROR
                    + ": health reconciliation did not pass"
                )
            self._recovery_ensure_stage(
                run_id=run_id,
                ordinal=10,
                stage="RECONCILE_HEALTH",
                status="PASS",
                detail=health_reconciliation,
            )
            run_metadata["persistence_prepare"] = persistence_prepare
            run_metadata["persistence_validation"] = (
                persistence_validation
            )
            run_metadata["persistence_transaction"] = (
                persistence_transaction
            )
            run_metadata["persistence_readback"] = persistence_readback
            run_metadata["health_reconciliation"] = (
                health_reconciliation
            )
            with self.store.connect() as c:
                c.execute(
                    """
                    UPDATE relational_runtime_runs
                    SET metadata_json=?
                    WHERE run_id=? AND relation_id=?
                    """,
                    (_json(run_metadata), run_id, relation_id),
                )

            refreshed = self._persistence_recovery_state(
                run_id=run_id,
                idempotency_key=idempotency_key,
            )
            receipt = refreshed["receipt"]
            if receipt is None:
                heads = self._latest_heads(
                    relation_id,
                    str(run["local_date"]),
                )
                feature_registry = (
                    run_metadata.get("feature_registry") or {}
                )
                receipt_payload = {
                    "schema": WRITEBACK_SCHEMA,
                    "relation_id": relation_id,
                    "run_id": run_id,
                    "local_date": str(run["local_date"]),
                    "boot_receipt_id":
                        str(run["boot_receipt_id"] or ""),
                    "source_horizon_sequence": int(
                        run["source_horizon_sequence"]
                    ),
                    "source_horizon":
                        run_metadata.get("source_horizon") or {},
                    "boot_manifest":
                        run_metadata.get("boot_manifest"),
                    "execution_plan":
                        run_metadata.get("execution_plan"),
                    "analytics_boot_gate":
                        run_metadata.get("analytics_boot_gate"),
                    "ordered_analytic_execution":
                        run_metadata.get(
                            "ordered_analytic_execution"
                        ),
                    "persistence_prepare":
                        persistence_prepare,
                    "persistence_validation":
                        persistence_validation,
                    "persistence_transaction":
                        persistence_transaction,
                    "persistence_readback":
                        persistence_readback,
                    "health_reconciliation":
                        health_reconciliation,
                    "feature_registry": feature_registry,
                    "feature_dispatch":
                        run_metadata.get("feature_dispatch"),
                    "no_data_status_emission":
                        run_metadata.get(
                            "no_data_status_emission"
                        ),
                    "day_rollover":
                        run_metadata.get("day_rollover"),
                    "prior_formal_eod_resolution": heads[
                        "prior_formal_eod_resolution"
                    ],
                    "daily_state":
                        run_metadata.get("daily_state"),
                    "artifact_resolution":
                        run_metadata.get(
                            "artifact_resolution"
                        ),
                    "stale_runtime_head_self_heal":
                        run_metadata.get(
                            "stale_runtime_head_self_heal"
                        ),
                    "canonical_heads":
                        run_metadata.get("canonical_heads"),
                    "feature_count":
                        refreshed["feature_count"],
                    "dashboard_section_count": len(
                        refreshed["dashboard_sections"]
                    ),
                    "all_features_emitted": (
                        refreshed["feature_count"]
                        == len(
                            feature_registry.get(
                                "enabled_feature_keys"
                            )
                            or []
                        )
                    ),
                    "all_dashboard_sections_audited": (
                        refreshed["dashboard_sections"]
                        == set(DASHBOARD_SECTIONS)
                    ),
                }
                receipt_id = (
                    "rel-writeback-" + uuid.uuid4().hex
                )
                self._write_receipt(
                    relation_id,
                    run_id,
                    "WRITEBACK",
                    "PENDING_COHERENCE",
                    receipt_payload,
                    receipt_id=receipt_id,
                )
                with self.store.connect() as c:
                    c.execute(
                        """
                        UPDATE relational_runtime_heads
                        SET latest_writeback_receipt_id=?,
                            status='RECEIPT_COHERENCE_PENDING',
                            updated_at=?
                        WHERE relation_id=? AND latest_run_id=?
                        """,
                        (
                            receipt_id,
                            utcnow(),
                            relation_id,
                            run_id,
                        ),
                    )
                    c.execute(
                        """
                        UPDATE relational_runtime_runs
                        SET writeback_receipt_id=?
                        WHERE run_id=? AND relation_id=?
                        """,
                        (receipt_id, run_id, relation_id),
                    )
                recovery_steps.append(
                    "WRITE_FINAL_RUN_RECEIPT"
                )
            else:
                receipt_id = str(receipt["receipt_id"])
                receipt_payload = _decode(
                    receipt["payload_json"], {}
                )

            refreshed = self._persistence_recovery_state(
                run_id=run_id,
                idempotency_key=idempotency_key,
            )
            if refreshed["coherence"] is None:
                with self.store.connect() as c:
                    c.execute(
                        """
                        UPDATE relational_runtime_heads
                        SET latest_writeback_receipt_id=?,
                            status='RECEIPT_COHERENCE_PENDING',
                            updated_at=?
                        WHERE relation_id=? AND latest_run_id=?
                        """,
                        (
                            receipt_id,
                            utcnow(),
                            relation_id,
                            run_id,
                        ),
                    )
                    c.execute(
                        """
                        UPDATE relational_runtime_runs
                        SET writeback_receipt_id=?
                        WHERE run_id=? AND relation_id=?
                        """,
                        (receipt_id, run_id, relation_id),
                    )
                receipt_coherence = (
                    self._reconcile_receipt_coherence(
                        relation_id=relation_id,
                        run_id=run_id,
                        receipt_id=receipt_id,
                        expected_payload=receipt_payload,
                    )
                )
                recovery_steps.append(
                    "RECONCILE_RECEIPT_COHERENCE"
                )
            else:
                receipt_coherence = (
                    self._recovery_coherence_object(
                        refreshed["coherence"]
                    )
                )
            if receipt_coherence["status"] != "PASS":
                raise RuntimeError(
                    PERSISTENCE_RECOVERY_ERROR
                    + ": receipt coherence did not pass"
                )
            receipt_payload["receipt_coherence"] = (
                receipt_coherence
            )
            with self.store.connect() as c:
                c.execute(
                    """
                    UPDATE relational_runtime_receipts
                    SET status='PASS',payload_json=?
                    WHERE receipt_id=? AND run_id=?
                    """,
                    (_json(receipt_payload), receipt_id, run_id),
                )
            self._recovery_ensure_stage(
                run_id=run_id,
                ordinal=11,
                stage="WRITE_FINAL_RUN_RECEIPT",
                status="PASS",
                detail=receipt_coherence,
            )

            refreshed = self._persistence_recovery_state(
                run_id=run_id,
                idempotency_key=idempotency_key,
            )
            journal_rows = refreshed["journal"]
            if len(journal_rows) == 0:
                persistence_journal = (
                    self._append_persistence_journal(
                        relation_id=relation_id,
                        run_id=run_id,
                        local_date=str(run["local_date"]),
                        receipt_id=receipt_id,
                        boot_receipt_id=str(
                            run["boot_receipt_id"] or ""
                        ),
                        source_horizon_sequence=int(
                            run["source_horizon_sequence"]
                        ),
                        source_horizon=(
                            run_metadata.get("source_horizon")
                            or {}
                        ),
                        persistence_transaction=
                            persistence_transaction,
                        persistence_readback=
                            persistence_readback,
                        health_reconciliation=
                            health_reconciliation,
                        receipt_coherence=
                            receipt_coherence,
                    )
                )
                recovery_steps.append(
                    "APPEND_PERSISTENCE_JOURNAL"
                )
            elif len(journal_rows) == 1:
                first = journal_rows[0]
                if (
                    str(first["record_type"])
                    != "COMMIT_RECEIPT"
                    or str(first["receipt_id"] or "")
                    != receipt_id
                    or str(first["transaction_id"] or "")
                    != persistence_transaction[
                        "transaction_id"
                    ]
                ):
                    raise RuntimeError(
                        PERSISTENCE_RECOVERY_ERROR
                        + ": partial journal cannot be completed"
                    )
                live_gates = list(
                    (
                        health_reconciliation.get(
                            "pending_live_validation"
                        )
                        or {}
                    ).keys()
                )
                verification_record = {
                    "record_type":
                        "READBACK_VERIFICATION",
                    "date": str(run["local_date"]),
                    "verifies_commit_receipt_id":
                        receipt_id,
                    "status": "VERIFIED",
                    "checks": {
                        "atomic_commit_decision": True,
                        "persistence_readback_verified":
                            True,
                        "health_reconciled": True,
                        "receipt_coherence_verified": True,
                        "runtime_receipt_matches_writeback_receipt":
                            True,
                    },
                    "remaining_live_gates": live_gates,
                    "commit_entry_id":
                        str(first["entry_id"]),
                    "commit_entry_sha256":
                        str(first["entry_sha256"]),
                }
                self._insert_persistence_journal_record(
                    relation_id=relation_id,
                    run_id=run_id,
                    record_type="READBACK_VERIFICATION",
                    receipt_id=receipt_id,
                    transaction_id=persistence_transaction[
                        "transaction_id"
                    ],
                    status="VERIFIED",
                    record=verification_record,
                )
                persistence_journal = (
                    self._recovery_journal_state(
                        relation_id=relation_id,
                        run_id=run_id,
                        receipt_id=receipt_id,
                        transaction_id=
                            persistence_transaction[
                                "transaction_id"
                            ],
                    )
                )
                recovery_steps.append(
                    "COMPLETE_PERSISTENCE_JOURNAL"
                )
            elif len(journal_rows) == 2:
                persistence_journal = (
                    self._recovery_journal_state(
                        relation_id=relation_id,
                        run_id=run_id,
                        receipt_id=receipt_id,
                        transaction_id=
                            persistence_transaction[
                                "transaction_id"
                            ],
                    )
                )
            else:
                raise RuntimeError(
                    PERSISTENCE_RECOVERY_ERROR
                    + ": journal has ambiguous duplicate state"
                )

            run_metadata["persistence_prepare"] = (
                persistence_prepare
            )
            run_metadata["persistence_validation"] = (
                persistence_validation
            )
            run_metadata["persistence_transaction"] = (
                persistence_transaction
            )
            run_metadata["persistence_readback"] = (
                persistence_readback
            )
            run_metadata["health_reconciliation"] = (
                health_reconciliation
            )
            run_metadata["receipt_coherence"] = (
                receipt_coherence
            )
            run_metadata["persistence_journal"] = (
                persistence_journal
            )
            with self.store.connect() as c:
                c.execute(
                    """
                    UPDATE relational_dashboard_audit
                    SET status='PASS',payload_json=?,created_at=?
                    WHERE run_id=?
                      AND section_key='FINAL_RUN_RECEIPT'
                    """,
                    (
                        _json({
                            "receipt_id": receipt_id,
                            "source_horizon":
                                run_metadata.get(
                                    "source_horizon"
                                )
                                or {},
                            "missing_data_status":
                                self._no_data_status(
                                    status="PASS",
                                    required_value=
                                        "writeback_receipt_id",
                                    available=True,
                                    reason=(
                                        "crash recovery completed "
                                        "durable writeback"
                                    ),
                                    scope="dashboard",
                                ),
                        }),
                        utcnow(),
                        run_id,
                    ),
                )
                c.execute(
                    """
                    UPDATE relational_runtime_runs
                    SET status='PASS',error_code=NULL,
                        writeback_receipt_id=?,
                        metadata_json=?,completed_at=?
                    WHERE run_id=? AND relation_id=?
                    """,
                    (
                        receipt_id,
                        _json(run_metadata),
                        utcnow(),
                        run_id,
                        relation_id,
                    ),
                )
                c.execute(
                    """
                    UPDATE relational_runtime_heads
                    SET latest_writeback_receipt_id=?,
                        status='PASS_VERIFIED_READBACK',
                        updated_at=?
                    WHERE relation_id=? AND latest_run_id=?
                    """,
                    (
                        receipt_id,
                        utcnow(),
                        relation_id,
                        run_id,
                    ),
                )
            verification = self.verify_consistency(
                relation_id,
                run_id=run_id,
            )
            if not verification["ok"]:
                with self.store.connect() as c:
                    c.execute(
                        """
                        UPDATE relational_runtime_runs
                        SET status='FAIL',error_code=?,completed_at=?
                        WHERE run_id=? AND relation_id=?
                        """,
                        (
                            PERSISTENCE_RECOVERY_ERROR,
                            utcnow(),
                            run_id,
                            relation_id,
                        ),
                    )
                    c.execute(
                        """
                        UPDATE relational_runtime_heads
                        SET status='PERSISTENCE_RECOVERY_BLOCKED',
                            updated_at=?
                        WHERE relation_id=? AND latest_run_id=?
                        """,
                        (utcnow(), relation_id, run_id),
                    )
                raise RuntimeError(
                    PERSISTENCE_RECOVERY_ERROR
                    + ": recovered run failed consistency: "
                    + ",".join(verification["errors"])
                )
            recovery_steps.append(
                "VERIFY_RECOVERED_RUNTIME"
            )
            outcome = "CRASH_RECOVERY_COMMIT_COMPLETED"
            final_run_status = "PASS"
            final_head_status = "PASS_VERIFIED_READBACK"

        result_core = {
            "schema": PERSISTENCE_RECOVERY_SCHEMA,
            "owner": "RecoveryCoordinator",
            "recovery_id": recovery_id,
            "idempotency_key": idempotency_key,
            "relation_id": relation_id,
            "run_id": run_id,
            "transaction_id":
                str(transaction["transaction_id"]),
            "durable_decision": decision,
            "outcome": outcome,
            "completed": True,
            "recovery_steps": recovery_steps,
            "transaction_reapplied": False,
            "durable_decision_rewritten": False,
            "raw_evidence_mutated": False,
            "final_run_status": final_run_status,
            "final_head_status": final_head_status,
            "formal_eod_mutated": False,
            "formal_eod_owner": "transaction 66",
        }
        result_sha256 = hashlib.sha256(
            _json(result_core).encode("utf-8")
        ).hexdigest()
        result = {
            **result_core,
            "result_sha256": result_sha256,
        }
        with self.store.connect() as c:
            c.execute(
                """
                INSERT INTO relational_persistence_recoveries(
                    recovery_id,idempotency_key,relation_id,run_id,
                    transaction_id,durable_decision,outcome,
                    completed,result_json,result_sha256,created_at
                ) VALUES(?,?,?,?,?,?,?,?,?,?,?)
                """,
                (
                    recovery_id,
                    idempotency_key,
                    relation_id,
                    run_id,
                    str(transaction["transaction_id"]),
                    decision,
                    outcome,
                    1,
                    _json(result),
                    result_sha256,
                    utcnow(),
                ),
            )
            retry = c.execute(
                """
                SELECT result_json
                FROM relational_persistence_retries
                WHERE run_id=? AND idempotency_key=?
                """,
                (run_id, idempotency_key),
            ).fetchone()
            if retry is not None:
                retry_result = _decode(
                    retry["result_json"], {}
                )
                retry_result[
                    "crash_recovery_completed"
                ] = True
                retry_result[
                    "crash_recovery_id"
                ] = recovery_id
                retry_result[
                    "crash_recovery_outcome"
                ] = outcome
                retry_core = dict(retry_result)
                retry_core.pop("result_sha256", None)
                retry_hash = hashlib.sha256(
                    _json(retry_core).encode("utf-8")
                ).hexdigest()
                retry_result["result_sha256"] = retry_hash
                c.execute(
                    """
                    UPDATE relational_persistence_retries
                    SET result_json=?,result_sha256=?
                    WHERE run_id=? AND idempotency_key=?
                    """,
                    (
                        _json(retry_result),
                        retry_hash,
                        run_id,
                        idempotency_key,
                    ),
                )
            current_run = c.execute(
                """
                SELECT metadata_json
                FROM relational_runtime_runs
                WHERE run_id=? AND relation_id=?
                """,
                (run_id, relation_id),
            ).fetchone()
            if current_run is not None:
                current_metadata = _decode(
                    current_run["metadata_json"], {}
                )
                current_metadata["persistence_recovery"] = result
                c.execute(
                    """
                    UPDATE relational_runtime_runs
                    SET metadata_json=?
                    WHERE run_id=? AND relation_id=?
                    """,
                    (_json(current_metadata), run_id, relation_id),
                )
        return result

    def _commit_or_abort_persistence_transaction(
        self,
        *,
        persistence_prepare: dict[str, Any],
        persistence_validation: dict[str, Any],
    ) -> tuple[
        dict[str, Any],
        dict[str, Any],
        dict[str, Any],
    ]:
        relation_id = str(
            persistence_prepare.get("relation_id") or ""
        )
        run_id = str(persistence_prepare.get("run_id") or "")
        prepare_id = str(
            persistence_prepare.get("prepare_id") or ""
        )
        validation_id = str(
            persistence_validation.get("validation_id") or ""
        )
        transaction_id = "rel-persist-tx-" + uuid.uuid4().hex

        prepare_core = {
            "schema": persistence_prepare.get("schema"),
            "owner": persistence_prepare.get("owner"),
            "prepare_id": prepare_id,
            "relation_id": relation_id,
            "run_id": run_id,
            "local_date": persistence_prepare.get("local_date"),
            "source_horizon_sequence": int(
                persistence_prepare.get(
                    "source_horizon_sequence"
                )
                or 0
            ),
            "required_inputs":
                persistence_prepare.get("required_inputs"),
            "staged_writes":
                persistence_prepare.get("staged_writes"),
            "component_hashes":
                persistence_prepare.get("component_hashes"),
        }
        expected_prepare_sha256 = hashlib.sha256(
            _json(prepare_core).encode("utf-8")
        ).hexdigest()
        validation_core = {
            "schema": persistence_validation.get("schema"),
            "owner": persistence_validation.get("owner"),
            "validation_id": validation_id,
            "prepare_id": prepare_id,
            "relation_id": relation_id,
            "run_id": run_id,
            "status": persistence_validation.get("status"),
            "checks": persistence_validation.get("checks"),
            "failures": persistence_validation.get("failures"),
            "source_errors":
                persistence_validation.get("source_errors"),
        }
        expected_validation_sha256 = hashlib.sha256(
            _json(validation_core).encode("utf-8")
        ).hexdigest()

        staged_writes = (
            persistence_prepare.get("staged_writes") or {}
        )
        component_hashes = (
            persistence_prepare.get("component_hashes") or {}
        )
        event_register_stage = (
            staged_writes.get("staged_event_register") or {}
        )
        runtime_stage = (
            staged_writes.get("staged_runtime_state") or {}
        )

        with self.store.connect() as c:
            durable_prepare = c.execute(
                """
                SELECT * FROM relational_persistence_prepares
                WHERE prepare_id=? AND relation_id=? AND run_id=?
                """,
                (prepare_id, relation_id, run_id),
            ).fetchone()
            durable_validation = c.execute(
                """
                SELECT * FROM relational_persistence_validations
                WHERE validation_id=? AND prepare_id=?
                  AND relation_id=? AND run_id=?
                """,
                (
                    validation_id,
                    prepare_id,
                    relation_id,
                    run_id,
                ),
            ).fetchone()
            prior_transaction = c.execute(
                """
                SELECT transaction_id
                FROM relational_persistence_transactions
                WHERE prepare_id=? OR run_id=?
                """,
                (prepare_id, run_id),
            ).fetchone()
            runtime_run = c.execute(
                """
                SELECT status FROM relational_runtime_runs
                WHERE run_id=? AND relation_id=?
                """,
                (run_id, relation_id),
            ).fetchone()
            runtime_head = c.execute(
                """
                SELECT latest_run_id,status
                FROM relational_runtime_heads
                WHERE relation_id=?
                """,
                (relation_id,),
            ).fetchone()
            durable_register = c.execute(
                """
                SELECT event_register_id,packet_cursor_sequence,
                       processed_horizon_sequence
                FROM relational_current_day_event_registers
                WHERE event_register_id=? AND relation_id=?
                """,
                (
                    str(
                        event_register_stage.get(
                            "event_register_id"
                        )
                        or ""
                    ),
                    relation_id,
                ),
            ).fetchone()
            component_rows = c.execute(
                """
                SELECT component_key,run_id,transaction_id,
                       component_sha256,state_json
                FROM relational_committed_component_state
                WHERE relation_id=?
                ORDER BY component_key
                """,
                (relation_id,),
            ).fetchall()

            if prior_transaction is not None:
                raise RuntimeError(
                    PERSISTENCE_TRANSACTION_ERROR
                    + ": duplicate transaction attempt; retry "
                    "semantics are owned by a later transaction"
                )

            durable_staged = (
                _decode(
                    durable_prepare["staged_writes_json"],
                    {},
                )
                if durable_prepare is not None
                else {}
            )
            durable_component_hashes = (
                _decode(
                    durable_prepare["component_hashes_json"],
                    {},
                )
                if durable_prepare is not None
                else {}
            )
            durable_validation_checks = (
                _decode(
                    durable_validation["checks_json"],
                    {},
                )
                if durable_validation is not None
                else {}
            )
            durable_validation_failures = (
                _decode(
                    durable_validation["failures_json"],
                    {},
                )
                if durable_validation is not None
                else {}
            )

            commit_checks = {
                "prepare_row_exists": durable_prepare is not None,
                "validation_row_exists":
                    durable_validation is not None,
                "prepare_validated": (
                    durable_prepare is not None
                    and str(durable_prepare["status"])
                    == "VALIDATED"
                    and str(
                        durable_prepare["validation_status"]
                    )
                    == "PASS"
                    and str(durable_prepare["commit_decision"])
                    == "UNDECIDED"
                    and int(durable_prepare["commit_applied"]) == 0
                    and int(
                        durable_prepare["readback_verified"]
                    )
                    == 0
                ),
                "validation_passed": (
                    durable_validation is not None
                    and str(durable_validation["status"]) == "PASS"
                    and durable_validation_checks
                    == persistence_validation.get("checks")
                    and durable_validation_failures
                    == {
                        "failures": [],
                        "source_errors": [],
                    }
                ),
                "prepare_payload_unchanged": (
                    durable_staged == staged_writes
                    and durable_component_hashes
                    == component_hashes
                    and (
                        durable_prepare is not None
                        and str(
                            durable_prepare["prepare_sha256"]
                        )
                        == expected_prepare_sha256
                        == str(
                            persistence_prepare.get(
                                "prepare_sha256"
                            )
                            or ""
                        )
                    )
                ),
                "validation_payload_unchanged": (
                    durable_validation is not None
                    and str(
                        durable_validation[
                            "validation_sha256"
                        ]
                    )
                    == expected_validation_sha256
                    == str(
                        persistence_validation.get(
                            "validation_sha256"
                        )
                        or ""
                    )
                ),
                "all_component_hashes_present": (
                    list(component_hashes)
                    == PERSISTENCE_PREPARE_REQUIRED_INPUTS
                    and all(
                        component_hashes.get(key)
                        == hashlib.sha256(
                            _json(staged_writes.get(key)).encode(
                                "utf-8"
                            )
                        ).hexdigest()
                        for key
                        in PERSISTENCE_PREPARE_REQUIRED_INPUTS
                    )
                ),
                "event_register_target_is_durable": (
                    durable_register is not None
                    and int(
                        event_register_stage.get(
                            "target_processed_horizon_sequence"
                        )
                        or 0
                    )
                    <= int(
                        durable_register[
                            "packet_cursor_sequence"
                        ]
                        or 0
                    )
                    and int(
                        event_register_stage.get(
                            "current_processed_horizon_sequence"
                        )
                        or 0
                    )
                    == int(
                        durable_register[
                            "processed_horizon_sequence"
                        ]
                        or 0
                    )
                ),
                "runtime_run_is_current": (
                    runtime_run is not None
                    and str(runtime_run["status"]) == "RUNNING"
                    and runtime_head is not None
                    and str(runtime_head["latest_run_id"] or "")
                    == run_id
                ),
                "validation_declares_no_failures": (
                    persistence_validation.get("status") == "PASS"
                    and persistence_validation.get("failures") == []
                    and persistence_validation.get(
                        "source_errors"
                    )
                    == []
                    and all(
                        bool(value)
                        for value in (
                            persistence_validation.get(
                                "checks"
                            )
                            or {}
                        ).values()
                    )
                ),
            }

            before_state = {
                str(row["component_key"]): {
                    "run_id": str(row["run_id"]),
                    "transaction_id": str(
                        row["transaction_id"]
                    ),
                    "component_sha256": str(
                        row["component_sha256"]
                    ),
                    "state": _decode(row["state_json"], {}),
                }
                for row in component_rows
            }
            decision = "COMMIT"
            status = "COMMITTED"
            commit_applied = True
            applied_components: list[str] = []
            error_code = None
            abort_reason = None

            if not all(commit_checks.values()):
                decision = "ABORT"
                status = "ABORTED"
                commit_applied = False
                error_code = PERSISTENCE_TRANSACTION_ERROR
                abort_reason = (
                    "validated transaction changed before atomic "
                    "commit"
                )
            else:
                c.execute("SAVEPOINT atomic_persistence_apply")
                try:
                    for key in PERSISTENCE_PREPARE_REQUIRED_INPUTS:
                        self._upsert_committed_component_state(
                            c,
                            relation_id=relation_id,
                            run_id=run_id,
                            transaction_id=transaction_id,
                            component_key=key,
                            component_sha256=str(
                                component_hashes[key]
                            ),
                            state=dict(staged_writes[key]),
                        )
                        applied_components.append(key)

                    c.execute(
                        """
                        UPDATE relational_current_day_event_registers
                        SET processed_horizon_sequence=?,updated_at=?
                        WHERE event_register_id=? AND relation_id=?
                        """,
                        (
                            int(
                                event_register_stage.get(
                                    "target_processed_horizon_sequence"
                                )
                                or 0
                            ),
                            utcnow(),
                            str(
                                event_register_stage.get(
                                    "event_register_id"
                                )
                                or ""
                            ),
                            relation_id,
                        ),
                    )
                    if c.execute(
                        "SELECT changes()"
                    ).fetchone()[0] != 1:
                        raise RuntimeError(
                            "event-register commit target disappeared"
                        )

                    c.execute(
                        """
                        UPDATE relational_runtime_heads
                        SET latest_event_sequence=?,
                            status='PERSISTENCE_COMMITTED_PENDING_READBACK',
                            updated_at=?
                        WHERE relation_id=? AND latest_run_id=?
                        """,
                        (
                            int(
                                runtime_stage.get(
                                    "source_horizon_sequence"
                                )
                                or 0
                            ),
                            utcnow(),
                            relation_id,
                            run_id,
                        ),
                    )
                    if c.execute(
                        "SELECT changes()"
                    ).fetchone()[0] != 1:
                        raise RuntimeError(
                            "runtime-head commit target disappeared"
                        )
                    c.execute(
                        "RELEASE atomic_persistence_apply"
                    )
                except Exception as exc:
                    c.execute(
                        "ROLLBACK TO atomic_persistence_apply"
                    )
                    c.execute(
                        "RELEASE atomic_persistence_apply"
                    )
                    decision = "ABORT"
                    status = "ABORTED"
                    commit_applied = False
                    applied_components = []
                    error_code = PERSISTENCE_TRANSACTION_ERROR
                    abort_reason = str(exc)

            after_rows = c.execute(
                """
                SELECT component_key,run_id,transaction_id,
                       component_sha256,state_json
                FROM relational_committed_component_state
                WHERE relation_id=?
                ORDER BY component_key
                """,
                (relation_id,),
            ).fetchall()
            after_state = {
                str(row["component_key"]): {
                    "run_id": str(row["run_id"]),
                    "transaction_id": str(
                        row["transaction_id"]
                    ),
                    "component_sha256": str(
                        row["component_sha256"]
                    ),
                    "state": _decode(row["state_json"], {}),
                }
                for row in after_rows
            }

            transaction_core = {
                "schema": PERSISTENCE_TRANSACTION_SCHEMA,
                "owner": "RuntimePersistenceManager",
                "transaction_id": transaction_id,
                "prepare_id": prepare_id,
                "validation_id": validation_id,
                "relation_id": relation_id,
                "run_id": run_id,
                "decision": decision,
                "status": status,
                "prepare_sha256": str(
                    persistence_prepare.get(
                        "prepare_sha256"
                    )
                    or ""
                ),
                "validation_sha256": str(
                    persistence_validation.get(
                        "validation_sha256"
                    )
                    or ""
                ),
                "component_hashes": component_hashes,
                "applied_components": applied_components,
                "before_state": before_state,
                "after_state": after_state,
                "error_code": error_code,
            }
            transaction_sha256 = hashlib.sha256(
                _json(transaction_core).encode("utf-8")
            ).hexdigest()
            transaction_metadata = {
                "source_architecture": "RC7 runtime architecture",
                "source_commit_step": "COMMIT",
                "sole_runtime_commit_authority": True,
                "raw_evidence_mutated": False,
                "transaction_local_outcome_record": True,
                "full_persistence_journal_written": False,
                "full_persistence_journal_owner":
                    "transaction 63",
                "post_commit_readback_performed": False,
                "post_commit_readback_owner": "transaction 60",
                "health_reconciliation_performed": False,
                "health_reconciliation_owner": "transaction 61",
                "receipt_coherence_reconciled": False,
                "receipt_coherence_owner": "transaction 62",
                "retry_semantics_activated": True,
                "retry_owner": "Recovery",
                "abort_reason": abort_reason,
                "commit_checks": commit_checks,
            }
            transaction = {
                **transaction_core,
                "transaction_sha256": transaction_sha256,
                "commit_applied": commit_applied,
                "readback_verified": False,
                "metadata": transaction_metadata,
            }

            prepare_metadata = dict(
                persistence_prepare.get("metadata") or {}
            )
            prepare_metadata.update(
                {
                    "sole_runtime_commit_authority_activated":
                        True,
                    "legacy_post_commit_path_still_active":
                        True,
                    "legacy_post_commit_mutation_authority":
                        False,
                    "atomic_commit_or_abort_performed":
                        True,
                    "persistence_transaction_id":
                        transaction_id,
                    "persistence_transaction_sha256":
                        transaction_sha256,
                    "commit_decision": decision,
                    "commit_applied": commit_applied,
                    "post_commit_readback_performed":
                        False,
                }
            )
            validation_metadata = dict(
                persistence_validation.get("metadata") or {}
            )
            validation_metadata.update(
                {
                    "atomic_commit_or_abort_performed":
                        True,
                    "persistence_transaction_id":
                        transaction_id,
                    "persistence_transaction_sha256":
                        transaction_sha256,
                    "commit_decision": decision,
                    "commit_applied": commit_applied,
                    "staged_writes_applied": commit_applied,
                    "post_commit_readback_performed":
                        False,
                }
            )

            updated_prepare = dict(persistence_prepare)
            updated_prepare["status"] = (
                "COMMITTED_PENDING_READBACK"
                if decision == "COMMIT"
                else "ABORTED"
            )
            updated_prepare["commit_decision"] = decision
            updated_prepare["commit_applied"] = commit_applied
            updated_prepare["readback_verified"] = False
            updated_prepare["metadata"] = prepare_metadata

            updated_validation = dict(
                persistence_validation
            )
            updated_validation["commit_decision"] = decision
            updated_validation["commit_applied"] = commit_applied
            updated_validation["readback_verified"] = False
            updated_validation["metadata"] = (
                validation_metadata
            )

            c.execute(
                """
                INSERT INTO relational_persistence_transactions(
                    transaction_id,prepare_id,validation_id,
                    relation_id,run_id,decision,status,
                    prepare_sha256,validation_sha256,
                    component_hashes_json,applied_components_json,
                    before_state_json,after_state_json,
                    transaction_sha256,error_code,metadata_json,
                    created_at
                ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                """,
                (
                    transaction_id,
                    prepare_id,
                    validation_id,
                    relation_id,
                    run_id,
                    decision,
                    status,
                    str(
                        persistence_prepare.get(
                            "prepare_sha256"
                        )
                        or ""
                    ),
                    str(
                        persistence_validation.get(
                            "validation_sha256"
                        )
                        or ""
                    ),
                    _json(component_hashes),
                    _json(applied_components),
                    _json(before_state),
                    _json(after_state),
                    transaction_sha256,
                    error_code,
                    _json(transaction_metadata),
                    utcnow(),
                ),
            )
            idempotency_key = self._persistence_idempotency_key(
                relation_id=relation_id,
                run_id=run_id,
                prepare_id=prepare_id,
                prepare_sha256=str(
                    persistence_prepare.get("prepare_sha256") or ""
                ),
            )
            c.execute(
                """
                INSERT INTO relational_persistence_idempotency(
                    idempotency_key,relation_id,run_id,prepare_id,
                    transaction_id,durable_decision,
                    transaction_sha256,created_at
                ) VALUES(?,?,?,?,?,?,?,?)
                """,
                (
                    idempotency_key,
                    relation_id,
                    run_id,
                    prepare_id,
                    transaction_id,
                    decision,
                    transaction_sha256,
                    utcnow(),
                ),
            )
            transaction["idempotency_key"] = idempotency_key
            transaction["retry_schema"] = PERSISTENCE_RETRY_SCHEMA
            transaction_metadata["idempotency_key"] = idempotency_key
            transaction_metadata["retry_schema"] = PERSISTENCE_RETRY_SCHEMA
            transaction["metadata"] = transaction_metadata
            c.execute(
                """
                UPDATE relational_persistence_transactions
                SET metadata_json=?
                WHERE transaction_id=? AND relation_id=? AND run_id=?
                """,
                (
                    _json(transaction_metadata),
                    transaction_id,
                    relation_id,
                    run_id,
                ),
            )
            prepare_metadata["persistence_idempotency_key"] = (
                idempotency_key
            )
            validation_metadata["persistence_idempotency_key"] = (
                idempotency_key
            )
            updated_prepare["metadata"] = prepare_metadata
            updated_validation["metadata"] = validation_metadata

            c.execute(
                """
                UPDATE relational_persistence_prepares
                SET status=?,commit_decision=?,commit_applied=?,
                    metadata_json=?
                WHERE prepare_id=? AND relation_id=? AND run_id=?
                """,
                (
                    updated_prepare["status"],
                    decision,
                    1 if commit_applied else 0,
                    _json(prepare_metadata),
                    prepare_id,
                    relation_id,
                    run_id,
                ),
            )
            c.execute(
                """
                UPDATE relational_persistence_validations
                SET metadata_json=?
                WHERE validation_id=? AND prepare_id=?
                  AND relation_id=? AND run_id=?
                """,
                (
                    _json(validation_metadata),
                    validation_id,
                    prepare_id,
                    relation_id,
                    run_id,
                ),
            )

        return updated_prepare, updated_validation, transaction

    def _verify_persistence_readback(
        self,
        *,
        persistence_prepare: dict[str, Any],
        persistence_validation: dict[str, Any],
        persistence_transaction: dict[str, Any],
    ) -> tuple[
        dict[str, Any],
        dict[str, Any],
        dict[str, Any],
        dict[str, Any],
    ]:
        relation_id = str(
            persistence_transaction.get("relation_id") or ""
        )
        run_id = str(persistence_transaction.get("run_id") or "")
        transaction_id = str(
            persistence_transaction.get("transaction_id") or ""
        )
        prepare_id = str(
            persistence_transaction.get("prepare_id") or ""
        )
        validation_id = str(
            persistence_transaction.get("validation_id") or ""
        )
        readback_id = "rel-persist-readback-" + uuid.uuid4().hex

        staged_writes = (
            persistence_prepare.get("staged_writes") or {}
        )
        expected_hashes = (
            persistence_transaction.get("component_hashes") or {}
        )
        event_register_stage = (
            staged_writes.get("staged_event_register") or {}
        )
        runtime_stage = (
            staged_writes.get("staged_runtime_state") or {}
        )
        temporal_stage = (
            staged_writes.get("staged_temporal_learning") or {}
        )
        expected_after_state = (
            persistence_transaction.get("after_state") or {}
        )

        with self.store.connect() as c:
            durable_transaction = c.execute(
                """
                SELECT * FROM relational_persistence_transactions
                WHERE transaction_id=? AND relation_id=? AND run_id=?
                """,
                (transaction_id, relation_id, run_id),
            ).fetchone()
            durable_prepare = c.execute(
                """
                SELECT * FROM relational_persistence_prepares
                WHERE prepare_id=? AND relation_id=? AND run_id=?
                """,
                (prepare_id, relation_id, run_id),
            ).fetchone()
            durable_validation = c.execute(
                """
                SELECT * FROM relational_persistence_validations
                WHERE validation_id=? AND relation_id=? AND run_id=?
                """,
                (validation_id, relation_id, run_id),
            ).fetchone()
            component_rows = c.execute(
                """
                SELECT component_key,run_id,transaction_id,
                       component_sha256,state_json
                FROM relational_committed_component_state
                WHERE relation_id=?
                ORDER BY component_key
                """,
                (relation_id,),
            ).fetchall()
            register_row = c.execute(
                """
                SELECT event_register_id,local_date,
                       packet_cursor_sequence,
                       processed_horizon_sequence,status
                FROM relational_current_day_event_registers
                WHERE event_register_id=? AND relation_id=?
                """,
                (
                    str(
                        event_register_stage.get(
                            "event_register_id"
                        )
                        or ""
                    ),
                    relation_id,
                ),
            ).fetchone()
            head_row = c.execute(
                """
                SELECT latest_run_id,local_date,
                       latest_event_sequence,status,
                       formal_eod_close_id
                FROM relational_runtime_heads
                WHERE relation_id=?
                """,
                (relation_id,),
            ).fetchone()

            current_component_state = {
                str(row["component_key"]): {
                    "run_id": str(row["run_id"]),
                    "transaction_id": str(
                        row["transaction_id"]
                    ),
                    "component_sha256": str(
                        row["component_sha256"]
                    ),
                    "state": _decode(row["state_json"], {}),
                }
                for row in component_rows
            }
            current_component_hashes = {
                key: value["component_sha256"]
                for key, value in current_component_state.items()
            }
            expected_local_date = str(
                persistence_prepare.get("local_date") or ""
            )
            expected_horizon = int(
                persistence_prepare.get(
                    "source_horizon_sequence"
                )
                or 0
            )
            runtime_heads = (
                runtime_stage.get("canonical_heads") or {}
            )
            expected_formal_head = (
                runtime_heads.get("heads", {})
                .get("formal_eod", {})
                .get("head_id")
            )

            checks = {
                "transaction_row_committed": (
                    durable_transaction is not None
                    and str(durable_transaction["decision"])
                    == "COMMIT"
                    and str(durable_transaction["status"])
                    == "COMMITTED"
                    and durable_transaction["error_code"] is None
                ),
                "prepare_row_committed": (
                    durable_prepare is not None
                    and str(durable_prepare["status"])
                    == "COMMITTED_PENDING_READBACK"
                    and str(durable_prepare["commit_decision"])
                    == "COMMIT"
                    and int(durable_prepare["commit_applied"]) == 1
                    and int(durable_prepare["readback_verified"]) == 0
                ),
                "validation_row_passed": (
                    durable_validation is not None
                    and str(durable_validation["status"]) == "PASS"
                ),
                "component_set_exact": (
                    set(expected_hashes)
                    == set(PERSISTENCE_PREPARE_REQUIRED_INPUTS)
                    and set(current_component_state)
                    == set(PERSISTENCE_PREPARE_REQUIRED_INPUTS)
                ),
                "component_hashes_match_commit": (
                    current_component_hashes == expected_hashes
                ),
                "component_payloads_match_commit": (
                    current_component_state == expected_after_state
                ),
                "all_components_bound_to_transaction": all(
                    item.get("run_id") == run_id
                    and item.get("transaction_id") == transaction_id
                    for item in current_component_state.values()
                ),
                "runtime_date_matches_local_date": (
                    runtime_stage.get("local_date")
                    == expected_local_date
                    and head_row is not None
                    and str(head_row["local_date"] or "")
                    == expected_local_date
                ),
                "runtime_formal_head_matches_current_heads": (
                    (
                        expected_formal_head is None
                        and head_row is not None
                        and head_row["formal_eod_close_id"] is None
                    )
                    or (
                        head_row is not None
                        and str(
                            head_row["formal_eod_close_id"] or ""
                        )
                        == str(expected_formal_head or "")
                    )
                ),
                "event_register_horizon_matches_commit": (
                    register_row is not None
                    and int(
                        register_row[
                            "processed_horizon_sequence"
                        ]
                        or 0
                    )
                    == int(
                        event_register_stage.get(
                            "target_processed_horizon_sequence"
                        )
                        or 0
                    )
                    <= int(
                        register_row[
                            "packet_cursor_sequence"
                        ]
                        or 0
                    )
                    and int(
                        register_row[
                            "processed_horizon_sequence"
                        ]
                        or 0
                    )
                    >= int(
                        event_register_stage.get(
                            "current_processed_horizon_sequence"
                        )
                        or 0
                    )
                ),
                "runtime_event_horizon_matches_commit": (
                    head_row is not None
                    and str(head_row["latest_run_id"] or "")
                    == run_id
                    and int(head_row["latest_event_sequence"] or 0)
                    == int(
                        runtime_stage.get(
                            "source_horizon_sequence"
                        )
                        or 0
                    )
                    >= expected_horizon
                ),
                "temporal_horizon_matches_prepared_state": (
                    (
                        temporal_stage.get(
                            "newest_eligible_observed_at"
                        )
                        is None
                    )
                    or (
                        temporal_stage.get(
                            "target_horizon_observed_at"
                        )
                        == temporal_stage.get(
                            "newest_eligible_observed_at"
                        )
                    )
                ),
                "runtime_head_pending_readback": (
                    head_row is not None
                    and str(head_row["status"])
                    == "PERSISTENCE_COMMITTED_PENDING_READBACK"
                ),
            }
            failures = [
                key for key, value in checks.items() if not value
            ]
            source_invariant_keys = {
                "runtime_date_matches_local_date",
                "runtime_formal_head_matches_current_heads",
                "event_register_horizon_matches_commit",
                "runtime_event_horizon_matches_commit",
                "temporal_horizon_matches_prepared_state",
            }
            source_errors = (
                [PERSISTENCE_SOURCE_WRITEBACK_MISMATCH]
                if any(key in source_invariant_keys for key in failures)
                else []
            )
            status = "PASS" if not failures else "BLOCKED"

            readback_core = {
                "schema": PERSISTENCE_READBACK_SCHEMA,
                "owner": "RuntimePersistenceManager",
                "readback_id": readback_id,
                "transaction_id": transaction_id,
                "prepare_id": prepare_id,
                "validation_id": validation_id,
                "relation_id": relation_id,
                "run_id": run_id,
                "status": status,
                "checks": checks,
                "failures": failures,
                "source_errors": source_errors,
                "component_hashes": current_component_hashes,
            }
            readback_sha256 = hashlib.sha256(
                _json(readback_core).encode("utf-8")
            ).hexdigest()
            readback_metadata = {
                "source_contract":
                    PERSISTENCE_SOURCE_WRITEBACK_CONTRACT,
                "source_commit_step": "READBACK_VERIFY",
                "all_committed_runtime_state_reread": True,
                "health_reconciliation_performed": False,
                "health_reconciliation_owner": "transaction 61",
                "receipt_coherence_reconciled": False,
                "receipt_coherence_owner": "transaction 62",
                "full_persistence_journal_written": False,
                "full_persistence_journal_owner": "transaction 63",
            }
            readback = {
                **readback_core,
                "readback_sha256": readback_sha256,
                "readback_verified": status == "PASS",
                "metadata": readback_metadata,
            }

            c.execute(
                """
                INSERT INTO relational_persistence_readbacks(
                    readback_id,transaction_id,prepare_id,validation_id,
                    relation_id,run_id,status,checks_json,failures_json,
                    source_errors_json,component_hashes_json,
                    readback_sha256,metadata_json,created_at
                ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                """,
                (
                    readback_id,
                    transaction_id,
                    prepare_id,
                    validation_id,
                    relation_id,
                    run_id,
                    status,
                    _json(checks),
                    _json(failures),
                    _json(source_errors),
                    _json(current_component_hashes),
                    readback_sha256,
                    _json(readback_metadata),
                    utcnow(),
                ),
            )

            prepare_metadata = dict(
                persistence_prepare.get("metadata") or {}
            )
            prepare_metadata.update(
                {
                    "post_commit_readback_performed": True,
                    "readback_id": readback_id,
                    "readback_sha256": readback_sha256,
                    "readback_verified": status == "PASS",
                }
            )
            validation_metadata = dict(
                persistence_validation.get("metadata") or {}
            )
            validation_metadata.update(
                {
                    "post_commit_readback_performed": True,
                    "readback_id": readback_id,
                    "readback_sha256": readback_sha256,
                    "readback_verified": status == "PASS",
                }
            )
            transaction_metadata = dict(
                persistence_transaction.get("metadata") or {}
            )
            transaction_metadata.update(
                {
                    "post_commit_readback_performed": True,
                    "readback_id": readback_id,
                    "readback_sha256": readback_sha256,
                    "readback_verified": status == "PASS",
                }
            )

            updated_prepare = dict(persistence_prepare)
            updated_prepare["status"] = (
                "READBACK_VERIFIED_PENDING_HEALTH"
                if status == "PASS"
                else "READBACK_BLOCKED"
            )
            updated_prepare["readback_verified"] = (
                status == "PASS"
            )
            updated_prepare["metadata"] = prepare_metadata

            updated_validation = dict(persistence_validation)
            updated_validation["readback_verified"] = (
                status == "PASS"
            )
            updated_validation["metadata"] = validation_metadata

            updated_transaction = dict(
                persistence_transaction
            )
            updated_transaction["readback_verified"] = (
                status == "PASS"
            )
            updated_transaction["metadata"] = (
                transaction_metadata
            )

            c.execute(
                """
                UPDATE relational_persistence_prepares
                SET status=?,readback_verified=?,metadata_json=?
                WHERE prepare_id=? AND relation_id=? AND run_id=?
                """,
                (
                    updated_prepare["status"],
                    1 if status == "PASS" else 0,
                    _json(prepare_metadata),
                    prepare_id,
                    relation_id,
                    run_id,
                ),
            )
            c.execute(
                """
                UPDATE relational_persistence_validations
                SET metadata_json=?
                WHERE validation_id=? AND relation_id=? AND run_id=?
                """,
                (
                    _json(validation_metadata),
                    validation_id,
                    relation_id,
                    run_id,
                ),
            )
            c.execute(
                """
                UPDATE relational_persistence_transactions
                SET metadata_json=?
                WHERE transaction_id=? AND relation_id=? AND run_id=?
                """,
                (
                    _json(transaction_metadata),
                    transaction_id,
                    relation_id,
                    run_id,
                ),
            )
            c.execute(
                """
                UPDATE relational_runtime_heads
                SET status=?,updated_at=?
                WHERE relation_id=? AND latest_run_id=?
                """,
                (
                    (
                        "PERSISTENCE_READBACK_VERIFIED_PENDING_HEALTH"
                        if status == "PASS"
                        else "PERSISTENCE_READBACK_BLOCKED"
                    ),
                    utcnow(),
                    relation_id,
                    run_id,
                ),
            )

        return (
            updated_prepare,
            updated_validation,
            updated_transaction,
            readback,
        )

    def _post_commit_health_statuses(
        self,
        verified_components: list[str],
    ) -> tuple[dict[str, str], dict[str, str]]:
        component_statuses = {
            component: "PASS_VERIFIED_READBACK"
            for component in verified_components
        }
        pending_live_validation = {
            "automatic_next_day_rollover":
                "PENDING_LIVE_VALIDATION",
            "automatic_new_event_writeback":
                "PENDING_LIVE_VALIDATION",
            "automatic_eod_head_promotion_readback":
                "PENDING_LIVE_VALIDATION",
        }
        return component_statuses, pending_live_validation

    def _reconcile_post_commit_health(
        self,
        *,
        persistence_readback: dict[str, Any],
        persistence_transaction: dict[str, Any],
    ) -> dict[str, Any]:
        relation_id = str(
            persistence_readback.get("relation_id") or ""
        )
        run_id = str(persistence_readback.get("run_id") or "")
        readback_id = str(
            persistence_readback.get("readback_id") or ""
        )
        transaction_id = str(
            persistence_transaction.get("transaction_id") or ""
        )
        reconciliation_id = (
            "rel-health-reconcile-" + uuid.uuid4().hex
        )
        verified_components = list(
            persistence_transaction.get("applied_components") or []
        )
        (
            component_statuses,
            pending_live_validation,
        ) = self._post_commit_health_statuses(
            verified_components
        )
        contradictory_components = [
            component
            for component, health_status in (
                component_statuses.items()
            )
            if health_status in {
                "PENDING_VALIDATION",
                "PATCHED_PENDING_VALIDATION",
            }
        ]

        with self.store.connect() as c:
            head_row = c.execute(
                """
                SELECT latest_run_id,status
                FROM relational_runtime_heads
                WHERE relation_id=?
                """,
                (relation_id,),
            ).fetchone()

            checks = {
                "readback_passed": (
                    persistence_readback.get("status") == "PASS"
                    and persistence_readback.get(
                        "readback_verified"
                    )
                    is True
                ),
                "verified_component_set_exact": (
                    verified_components
                    == PERSISTENCE_PREPARE_REQUIRED_INPUTS
                    and set(
                        persistence_readback.get(
                            "component_hashes"
                        )
                        or {}
                    )
                    == set(PERSISTENCE_PREPARE_REQUIRED_INPUTS)
                ),
                "all_verified_components_pass_verified_readback":
                    (
                        list(component_statuses)
                        == PERSISTENCE_PREPARE_REQUIRED_INPUTS
                        and all(
                            status
                            == "PASS_VERIFIED_READBACK"
                            for status in component_statuses.values()
                        )
                    ),
                "no_verified_pending_contradiction": (
                    not contradictory_components
                ),
                "pending_live_validation_separate": (
                    bool(pending_live_validation)
                    and all(
                        status == "PENDING_LIVE_VALIDATION"
                        for status in (
                            pending_live_validation.values()
                        )
                    )
                    and not (
                        set(component_statuses)
                        & set(pending_live_validation)
                    )
                ),
                "runtime_head_ready_for_reconciliation": (
                    head_row is not None
                    and str(head_row["latest_run_id"] or "")
                    == run_id
                    and str(head_row["status"])
                    == (
                        "PERSISTENCE_READBACK_VERIFIED_"
                        "PENDING_HEALTH"
                    )
                ),
            }
            failures = [
                key for key, value in checks.items() if not value
            ]
            status = "PASS" if not failures else "BLOCKED"
            metadata = {
                "source_contract":
                    "Growth Engine V2 — Runtime Writeback Contract v1.1",
                "source_regression":
                    "GE_Targeted_Regression_Run_03_2026-09-14",
                "source_commit_step": "RECONCILE_HEALTH",
                "verified_status": "PASS_VERIFIED_READBACK",
                "forbidden_verified_status":
                    "PENDING_VALIDATION",
                "pending_live_validation_status":
                    "PENDING_LIVE_VALIDATION",
                "receipt_coherence_reconciled": False,
                "receipt_coherence_owner": "transaction 62",
                "full_persistence_journal_written": False,
                "full_persistence_journal_owner": "transaction 63",
            }
            preliminary_core = {
                "schema": HEALTH_RECONCILIATION_SCHEMA,
                "owner": "HealthReconciler",
                "reconciliation_id": reconciliation_id,
                "readback_id": readback_id,
                "transaction_id": transaction_id,
                "relation_id": relation_id,
                "run_id": run_id,
                "status": status,
                "component_statuses": component_statuses,
                "pending_live_validation":
                    pending_live_validation,
                "checks": checks,
                "failures": failures,
                "error_code": (
                    None
                    if status == "PASS"
                    else HEALTH_RECONCILIATION_ERROR
                ),
            }
            preliminary_hash = hashlib.sha256(
                _json(preliminary_core).encode("utf-8")
            ).hexdigest()
            c.execute(
                """
                INSERT INTO relational_health_reconciliations(
                    reconciliation_id,readback_id,transaction_id,
                    relation_id,run_id,status,component_statuses_json,
                    pending_live_validation_json,checks_json,
                    failures_json,reconciliation_sha256,error_code,
                    metadata_json,created_at
                ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                """,
                (
                    reconciliation_id,
                    readback_id,
                    transaction_id,
                    relation_id,
                    run_id,
                    status,
                    _json(component_statuses),
                    _json(pending_live_validation),
                    _json(checks),
                    _json(failures),
                    preliminary_hash,
                    (
                        None
                        if status == "PASS"
                        else HEALTH_RECONCILIATION_ERROR
                    ),
                    _json(metadata),
                    utcnow(),
                ),
            )
            c.execute(
                """
                UPDATE relational_runtime_heads
                SET status=?,updated_at=?
                WHERE relation_id=? AND latest_run_id=?
                """,
                (
                    (
                        "HEALTH_RECONCILED_PENDING_RECEIPT"
                        if status == "PASS"
                        else "HEALTH_RECONCILIATION_BLOCKED"
                    ),
                    utcnow(),
                    relation_id,
                    run_id,
                ),
            )

            persisted = c.execute(
                """
                SELECT * FROM relational_health_reconciliations
                WHERE reconciliation_id=? AND run_id=?
                """,
                (reconciliation_id, run_id),
            ).fetchone()
            reread_head = c.execute(
                """
                SELECT latest_run_id,status
                FROM relational_runtime_heads
                WHERE relation_id=?
                """,
                (relation_id,),
            ).fetchone()

            checks["health_state_reread_matches_written_state"] = (
                persisted is not None
                and _decode(
                    persisted["component_statuses_json"],
                    {},
                )
                == component_statuses
                and _decode(
                    persisted["pending_live_validation_json"],
                    {},
                )
                == pending_live_validation
                and _decode(persisted["checks_json"], {})
                == {
                    key: value
                    for key, value in checks.items()
                    if key
                    != "health_state_reread_matches_written_state"
                    and key
                    != "runtime_state_reread_matches_health_state"
                }
            )
            checks["runtime_state_reread_matches_health_state"] = (
                reread_head is not None
                and str(reread_head["latest_run_id"] or "")
                == run_id
                and str(reread_head["status"])
                == (
                    "HEALTH_RECONCILED_PENDING_RECEIPT"
                    if status == "PASS"
                    else "HEALTH_RECONCILIATION_BLOCKED"
                )
            )
            failures = [
                key for key, value in checks.items() if not value
            ]
            status = "PASS" if not failures else "BLOCKED"
            error_code = (
                None
                if status == "PASS"
                else HEALTH_RECONCILIATION_ERROR
            )
            reconciliation_core = {
                "schema": HEALTH_RECONCILIATION_SCHEMA,
                "owner": "HealthReconciler",
                "reconciliation_id": reconciliation_id,
                "readback_id": readback_id,
                "transaction_id": transaction_id,
                "relation_id": relation_id,
                "run_id": run_id,
                "status": status,
                "component_statuses": component_statuses,
                "pending_live_validation":
                    pending_live_validation,
                "checks": checks,
                "failures": failures,
                "error_code": error_code,
            }
            reconciliation_sha256 = hashlib.sha256(
                _json(reconciliation_core).encode("utf-8")
            ).hexdigest()
            metadata["health_state_reread_performed"] = True
            metadata["runtime_state_reread_performed"] = True
            c.execute(
                """
                UPDATE relational_health_reconciliations
                SET status=?,checks_json=?,failures_json=?,
                    reconciliation_sha256=?,error_code=?,
                    metadata_json=?
                WHERE reconciliation_id=? AND run_id=?
                """,
                (
                    status,
                    _json(checks),
                    _json(failures),
                    reconciliation_sha256,
                    error_code,
                    _json(metadata),
                    reconciliation_id,
                    run_id,
                ),
            )
            c.execute(
                """
                UPDATE relational_runtime_heads
                SET status=?,updated_at=?
                WHERE relation_id=? AND latest_run_id=?
                """,
                (
                    (
                        "HEALTH_RECONCILED_PENDING_RECEIPT"
                        if status == "PASS"
                        else "HEALTH_RECONCILIATION_BLOCKED"
                    ),
                    utcnow(),
                    relation_id,
                    run_id,
                ),
            )

        return {
            **reconciliation_core,
            "reconciliation_sha256": reconciliation_sha256,
            "health_reconciled": status == "PASS",
            "metadata": metadata,
        }

    def _insert_persistence_journal_record(
        self,
        *,
        relation_id: str,
        run_id: str,
        record_type: str,
        receipt_id: str,
        transaction_id: str,
        status: str,
        record: dict[str, Any],
    ) -> dict[str, Any]:
        with self.store.connect() as c:
            previous = c.execute(
                """
                SELECT sequence,entry_sha256
                FROM relational_persistence_journal
                WHERE relation_id=?
                ORDER BY sequence DESC LIMIT 1
                """,
                (relation_id,),
            ).fetchone()
            sequence = (
                int(previous["sequence"]) + 1
                if previous is not None
                else 1
            )
            previous_entry_sha256 = (
                str(previous["entry_sha256"])
                if previous is not None
                else None
            )
            entry_id = "rel-persist-journal-" + uuid.uuid4().hex
            entry_core = {
                "schema": PERSISTENCE_JOURNAL_SCHEMA,
                "owner": "Journal",
                "entry_id": entry_id,
                "relation_id": relation_id,
                "run_id": run_id,
                "sequence": sequence,
                "record_type": record_type,
                "receipt_id": receipt_id,
                "transaction_id": transaction_id,
                "status": status,
                "record": record,
                "previous_entry_sha256":
                    previous_entry_sha256,
            }
            entry_sha256 = hashlib.sha256(
                _json(entry_core).encode("utf-8")
            ).hexdigest()
            created_at = utcnow()
            c.execute(
                """
                INSERT INTO relational_persistence_journal(
                    entry_id,relation_id,run_id,sequence,record_type,
                    receipt_id,transaction_id,status,record_json,
                    previous_entry_sha256,entry_sha256,created_at
                ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)
                """,
                (
                    entry_id,
                    relation_id,
                    run_id,
                    sequence,
                    record_type,
                    receipt_id,
                    transaction_id,
                    status,
                    _json(record),
                    previous_entry_sha256,
                    entry_sha256,
                    created_at,
                ),
            )
        return {
            **entry_core,
            "entry_sha256": entry_sha256,
            "created_at": created_at,
        }

    def _append_persistence_journal(
        self,
        *,
        relation_id: str,
        run_id: str,
        local_date: str,
        receipt_id: str,
        boot_receipt_id: str,
        source_horizon_sequence: int,
        source_horizon: dict[str, Any],
        persistence_transaction: dict[str, Any],
        persistence_readback: dict[str, Any],
        health_reconciliation: dict[str, Any],
        receipt_coherence: dict[str, Any],
    ) -> dict[str, Any]:
        transaction_id = str(
            persistence_transaction.get("transaction_id") or ""
        )
        live_gates = list(
            (
                health_reconciliation.get(
                    "pending_live_validation"
                )
                or {}
            ).keys()
        )
        writes = list(
            persistence_transaction.get("applied_components") or []
        ) + [
            "persistence_readback",
            "health_reconciliation",
            "receipt_coherence",
            "writeback_receipt",
        ]
        commit_record = {
            "commit_receipt_id": receipt_id,
            "date": local_date,
            "type": "RUNTIME_PERSISTENCE_COMMIT",
            "source_horizon_sequence":
                int(source_horizon_sequence),
            "source_horizon": source_horizon,
            "boot_receipt_id": boot_receipt_id,
            "transaction_id": transaction_id,
            "writes": writes,
            "readback_status": "VERIFIED",
            "transaction_sha256":
                persistence_transaction.get(
                    "transaction_sha256"
                ),
            "readback_sha256":
                persistence_readback.get("readback_sha256"),
            "reconciliation_sha256":
                health_reconciliation.get(
                    "reconciliation_sha256"
                ),
            "coherence_sha256":
                receipt_coherence.get("coherence_sha256"),
            "remaining_live_gates": live_gates,
        }
        commit_entry = self._insert_persistence_journal_record(
            relation_id=relation_id,
            run_id=run_id,
            record_type="COMMIT_RECEIPT",
            receipt_id=receipt_id,
            transaction_id=transaction_id,
            status="VERIFIED",
            record=commit_record,
        )

        verification_checks = {
            "atomic_commit_decision": (
                persistence_transaction.get("decision")
                == "COMMIT"
            ),
            "persistence_readback_verified": (
                persistence_readback.get("status") == "PASS"
                and persistence_readback.get(
                    "readback_verified"
                )
                is True
            ),
            "health_reconciled": (
                health_reconciliation.get("status") == "PASS"
                and health_reconciliation.get(
                    "health_reconciled"
                )
                is True
            ),
            "receipt_coherence_verified": (
                receipt_coherence.get("status") == "PASS"
                and receipt_coherence.get("coherent") is True
            ),
            "runtime_receipt_matches_writeback_receipt": (
                receipt_coherence.get(
                    "runtime_latest_verified_receipt"
                )
                == receipt_id
                == receipt_coherence.get(
                    "writeback_latest_commit_receipt_id"
                )
            ),
        }
        verification_record = {
            "record_type": "READBACK_VERIFICATION",
            "date": local_date,
            "verifies_commit_receipt_id": receipt_id,
            "status": "VERIFIED",
            "checks": verification_checks,
            "remaining_live_gates": live_gates,
            "commit_entry_id": commit_entry["entry_id"],
            "commit_entry_sha256":
                commit_entry["entry_sha256"],
        }
        verification_entry = (
            self._insert_persistence_journal_record(
                relation_id=relation_id,
                run_id=run_id,
                record_type="READBACK_VERIFICATION",
                receipt_id=receipt_id,
                transaction_id=transaction_id,
                status="VERIFIED",
                record=verification_record,
            )
        )
        return {
            "schema": PERSISTENCE_JOURNAL_SCHEMA,
            "owner": "Journal",
            "status": "PASS",
            "relation_id": relation_id,
            "run_id": run_id,
            "receipt_id": receipt_id,
            "transaction_id": transaction_id,
            "append_only": True,
            "record_types": [
                "COMMIT_RECEIPT",
                "READBACK_VERIFICATION",
            ],
            "entries": [commit_entry, verification_entry],
            "entry_count": 2,
            "latest_sequence":
                verification_entry["sequence"],
            "latest_entry_sha256":
                verification_entry["entry_sha256"],
            "source_log": "GE_Persistence_Journal.jsonl",
            "source_write_receipt_error":
                PERSISTENCE_JOURNAL_SOURCE_ERROR,
            "retry_semantics_activated": True,
            "retry_semantics_owner": "Recovery",
        }

    def _reconcile_receipt_coherence(
        self,
        *,
        relation_id: str,
        run_id: str,
        receipt_id: str,
        expected_payload: dict[str, Any],
    ) -> dict[str, Any]:
        coherence_id = "rel-receipt-coherence-" + uuid.uuid4().hex
        with self.store.connect() as c:
            receipt_row = c.execute(
                """
                SELECT * FROM relational_runtime_receipts
                WHERE receipt_id=? AND relation_id=? AND run_id=?
                  AND receipt_kind='WRITEBACK'
                """,
                (receipt_id, relation_id, run_id),
            ).fetchone()
            run_row = c.execute(
                """
                SELECT run_id,relation_id,status,writeback_receipt_id,
                       metadata_json
                FROM relational_runtime_runs
                WHERE run_id=? AND relation_id=?
                """,
                (run_id, relation_id),
            ).fetchone()
            head_row = c.execute(
                """
                SELECT latest_run_id,latest_writeback_receipt_id,status
                FROM relational_runtime_heads
                WHERE relation_id=?
                """,
                (relation_id,),
            ).fetchone()

            runtime_latest_verified_receipt = (
                str(run_row["writeback_receipt_id"] or "")
                if run_row is not None
                else ""
            )
            writeback_latest_commit_receipt_id = (
                str(head_row["latest_writeback_receipt_id"] or "")
                if head_row is not None
                else ""
            )
            durable_payload = (
                _decode(receipt_row["payload_json"], {})
                if receipt_row is not None
                else {}
            )
            run_metadata = (
                _decode(run_row["metadata_json"], {})
                if run_row is not None
                else {}
            )
            health_reconciliation = (
                run_metadata.get("health_reconciliation")
                if isinstance(
                    run_metadata.get("health_reconciliation"),
                    dict,
                )
                else None
            )
            checks = {
                "writeback_receipt_durable": (
                    receipt_row is not None
                    and str(receipt_row["receipt_kind"])
                    == "WRITEBACK"
                    and str(receipt_row["status"])
                    == "PENDING_COHERENCE"
                ),
                "writeback_receipt_payload_matches_commit":
                    durable_payload == expected_payload,
                "runtime_state_points_to_receipt": (
                    run_row is not None
                    and str(run_row["run_id"]) == run_id
                    and str(run_row["relation_id"]) == relation_id
                    and str(run_row["status"]) == "RUNNING"
                    and runtime_latest_verified_receipt == receipt_id
                ),
                "writeback_state_points_to_receipt": (
                    head_row is not None
                    and str(head_row["latest_run_id"] or "") == run_id
                    and str(head_row["status"])
                    == "RECEIPT_COHERENCE_PENDING"
                    and writeback_latest_commit_receipt_id
                    == receipt_id
                ),
                "runtime_latest_verified_receipt_equals_writeback_latest_commit_receipt_id":
                    (
                        bool(runtime_latest_verified_receipt)
                        and runtime_latest_verified_receipt
                        == writeback_latest_commit_receipt_id
                    ),
                "post_commit_health_reconciled": (
                    health_reconciliation is not None
                    and health_reconciliation.get("status") == "PASS"
                    and health_reconciliation.get(
                        "health_reconciled"
                    )
                    is True
                ),
            }
            failures = [
                key for key, value in checks.items() if not value
            ]
            status = "PASS" if not failures else "BLOCKED"
            error_code = (
                None if status == "PASS" else RECEIPT_COHERENCE_ERROR
            )
            metadata = {
                "source_contract":
                    "Growth Engine V2 — Runtime Writeback Contract v1.2",
                "source_regression":
                    "GE_Targeted_Regression_Run_04_2026-09-14",
                "source_invariant":
                    "RuntimeState.writeback.latest_verified_receipt == "
                    "WritebackState.latest_commit_receipt_id",
                "runtime_state_mapping":
                    "relational_runtime_runs.writeback_receipt_id",
                "writeback_state_mapping":
                    "relational_runtime_heads.latest_writeback_receipt_id",
                "persistence_journal_written": False,
                "persistence_journal_owner": "transaction 63",
                "idempotent_retry_activated": True,
                "idempotent_retry_owner": "Recovery",
                "idempotent_retry_performed": False,
            }
            coherence_core = {
                "schema": RECEIPT_COHERENCE_SCHEMA,
                "owner": "ReceiptReconciler",
                "coherence_id": coherence_id,
                "receipt_id": receipt_id,
                "relation_id": relation_id,
                "run_id": run_id,
                "status": status,
                "runtime_latest_verified_receipt":
                    runtime_latest_verified_receipt,
                "writeback_latest_commit_receipt_id":
                    writeback_latest_commit_receipt_id,
                "checks": checks,
                "failures": failures,
                "error_code": error_code,
            }
            coherence_sha256 = hashlib.sha256(
                _json(coherence_core).encode("utf-8")
            ).hexdigest()
            coherence = {
                **coherence_core,
                "coherence_sha256": coherence_sha256,
                "coherent": status == "PASS",
                "metadata": metadata,
            }
            c.execute(
                """
                INSERT INTO relational_receipt_coherences(
                    coherence_id,receipt_id,relation_id,run_id,status,
                    runtime_latest_verified_receipt,
                    writeback_latest_commit_receipt_id,
                    checks_json,failures_json,coherence_sha256,
                    error_code,metadata_json,created_at
                ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)
                """,
                (
                    coherence_id,
                    receipt_id,
                    relation_id,
                    run_id,
                    status,
                    runtime_latest_verified_receipt,
                    writeback_latest_commit_receipt_id,
                    _json(checks),
                    _json(failures),
                    coherence_sha256,
                    error_code,
                    _json(metadata),
                    utcnow(),
                ),
            )
        return coherence

    def _write_receipt(
        self,
        relation_id: str,
        run_id: str,
        kind: str,
        status: str,
        payload: dict[str, Any],
        *,
        receipt_id: str | None = None,
    ) -> str:
        receipt_id = receipt_id or (
            f"rel-{kind.lower()}-{uuid.uuid4().hex}"
        )
        with self.store.connect() as c:
            c.execute(
                """
                INSERT INTO relational_runtime_receipts VALUES(?,?,?,?,?,?,?)
                """,
                (
                    receipt_id,
                    relation_id,
                    run_id,
                    kind,
                    status,
                    _json(payload),
                    utcnow(),
                ),
            )
        return receipt_id

    def _feature_status(
        self,
        feature_key: str,
        relation_state: dict[str, Any],
        heads: dict[str, Any],
    ) -> tuple[str, dict[str, Any]]:
        summary = relation_state.get("summary") or {}
        if feature_key == "CROSS_CHANNEL_CONTEXT":
            channels = {
                str(item.get("channel") or "")
                for item in relation_state.get("events") or []
                if str(item.get("channel") or "")
            }
            return (
                ("PASS" if len(channels) > 1 else "NO_OP"),
                {"channels": sorted(channels)},
            )
        if feature_key == "CROSS_DAY_PENDING_BRANCH":
            relation_id = (
                relation_state.get("relations", [{}])[0].get(
                    "relation_id"
                )
                if relation_state.get("relations")
                else ""
            )
            branches = (
                self.list_pending_branches(
                    relation_id,
                    status="OPEN",
                    limit=500,
                )
                if relation_id
                else []
            )
            return (
                "PASS" if branches else "NO_OP",
                {
                    "open_branch_count": len(branches),
                    "open_branches": branches,
                    "prior_formal_eod":
                        heads.get("prior_formal_eod"),
                    "pending_is_negative_evidence": False,
                    "branch_resolution_performed": False,
                },
            )
        if feature_key in {"DC_OBS10", "RC_NESTED_CONTROLLER_VIEW"}:
            has_snapshot = bool(heads.get("latest_snapshot"))
            return (
                "PASS" if has_snapshot else "UNKNOWN",
                {"latest_snapshot": heads.get("latest_snapshot")},
            )
        if feature_key == "LIVE_CALIBRATION_OVERLAY":
            if self.overlay is None:
                return ("UNKNOWN", {"reason": "calibration overlay unavailable"})
            overlay_state = self.overlay.state(
                relation_state.get("relations", [{}])[0].get("relation_id")
                if relation_state.get("relations")
                else ""
            )
            count = len(overlay_state.get("overlays") or [])
            return (
                "PASS" if count else "NO_OP",
                {
                    "overlay_count": count,
                    "residual_count": len(overlay_state.get("residuals") or []),
                    "floor_candidate_count": len(
                        overlay_state.get("floor_candidates") or []
                    ),
                    "operational_wall_mutated": False,
                },
            )
        if feature_key == "CONVERSATION_METER":
            relation_id = (
                relation_state.get("relations", [{}])[0].get(
                    "relation_id"
                )
                if relation_state.get("relations")
                else ""
            )
            if not relation_id:
                return (
                    "UNKNOWN",
                    {
                        "reason": "relation unavailable for conversation meter",
                        "today_scoped": True,
                        "meter_promoted_to_evidence": False,
                    },
                )
            with self.store.connect() as con:
                runtime_row = con.execute(
                    """
                    SELECT h.local_date,r.mode
                    FROM relational_runtime_heads h
                    LEFT JOIN relational_runtime_runs r
                      ON r.run_id=h.latest_run_id
                    WHERE h.relation_id=?
                    """,
                    (relation_id,),
                ).fetchone()
            if runtime_row is None:
                return (
                    "UNKNOWN",
                    {
                        "reason": "current-day runtime head unavailable",
                        "today_scoped": True,
                        "meter_promoted_to_evidence": False,
                    },
                )
            mode = str(runtime_row["mode"] or "").upper()
            run_context = (
                "MORNING"
                if "MORNING" in mode
                else "STATUS"
                if "STATUS" in mode
                else "INTRADAY"
            )
            local_date = str(runtime_row["local_date"])
            timeline = heads.get("current_timeline") or {}
            state_horizon = str(
                timeline.get("as_of")
                or local_date
            )
            item = self.conversation_meter.evaluate_current_day(
                relation_id=relation_id,
                local_date=local_date,
                run_context=run_context,
                state_horizon=state_horizon,
                note="automatic runtime feature dispatch",
                actor="relational-runtime",
            )
            meter_status = str(item["status"])
            runtime_status = {
                "ACTIVE": "PASS",
                "OPEN_EMPTY": "NO_OP",
                "NO_OP": "NO_OP",
                "PARTIAL": "PARTIAL",
            }.get(meter_status, "UNKNOWN")
            result = item.get("result") or {}
            return (
                runtime_status,
                {
                    "evaluation_id": item["evaluation_id"],
                    "local_date": item["local_date"],
                    "result_state": item["result_state"],
                    "meter_status": meter_status,
                    "meter_state": item["meter_state"],
                    "traffic_event_count": item["traffic_event_count"],
                    "action_observation_count":
                        item["action_observation_count"],
                    "response_observation_count":
                        result.get("response_observation_count", 0),
                    "reciprocity_observation_count":
                        result.get("reciprocity_observation_count", 0),
                    "initiation_observation_count":
                        result.get("initiation_observation_count", 0),
                    "sustain_observation_count":
                        result.get("sustain_observation_count", 0),
                    "escalation_observation_count":
                        result.get("escalation_observation_count", 0),
                    "affordance_observation_count":
                        result.get("affordance_observation_count", 0),
                    "affordance_observations":
                        result.get("affordance_observations", []),
                    "current_day_event_ids":
                        result.get("current_day_event_ids", []),
                    "source_manifest_sha256":
                        item["source_manifest_sha256"],
                    "today_scoped": True,
                    "open_empty_is_valid": True,
                    "prior_day_backfill_performed": False,
                    "missing_observation_treated_as_negative": False,
                    "meter_promoted_to_evidence": False,
                    "relationship_wall_mutated": False,
                    "calibration_mutated": False,
                    "consent_mutated": False,
                    "hidden_state_inferred": False,
                },
            )
        if feature_key in {"AFF_LOCAL_ESCALATION", "CONVERSATION_INVITATION"}:
            return (
                "PASS" if int(summary.get("actions") or 0) > 0 else "NO_OP",
                {"action_count": int(summary.get("actions") or 0)},
            )
        if feature_key == "TARGET_LANGUAGE_WORD_OF_DAY":
            relation_id = (
                relation_state.get("relations", [{}])[0].get(
                    "relation_id"
                )
                if relation_state.get("relations")
                else ""
            )
            if not relation_id:
                return (
                    "UNKNOWN",
                    {
                        "reason": "relation unavailable for target-language word-of-day",
                        "latvian_primary": True,
                        "german_secondary": True,
                        "english_vocabulary_selected": False,
                    },
                )
            with self.store.connect() as con:
                runtime_row = con.execute(
                    """
                    SELECT local_date
                    FROM relational_runtime_heads
                    WHERE relation_id=?
                    """,
                    (relation_id,),
                ).fetchone()
            if runtime_row is None:
                return (
                    "UNKNOWN",
                    {
                        "reason": "current runtime date unavailable for target-language word-of-day",
                        "latvian_primary": True,
                        "german_secondary": True,
                        "english_vocabulary_selected": False,
                    },
                )
            local_date = str(runtime_row["local_date"])
            item = self.target_language_word_of_day.latest_evaluation(
                relation_id,
                local_date=local_date,
            )
            if item is None:
                return (
                    "UNKNOWN",
                    {
                        "reason": (
                            "current-day target-language word-of-day receipt unavailable; "
                            "do not invent a language plan or English vocabulary substitute"
                        ),
                        "local_date": local_date,
                        "latvian_primary": True,
                        "german_secondary": True,
                        "english_vocabulary_selected": False,
                        "retention_credit_awarded": False,
                        "weekly_state_machine_applied": False,
                    },
                )
            source_status = str(item["status"])
            runtime_status = (
                "PASS"
                if source_status == "ACTIVE"
                else "PARTIAL"
                if source_status == "MISSCOPED"
                else "UNKNOWN"
            )
            return (
                runtime_status,
                {
                    "evaluation_id": item["evaluation_id"],
                    "local_date": item["local_date"],
                    "result_state": item["result_state"],
                    "word_status": source_status,
                    "selected_language": item["selected_language"],
                    "selected_word": item["selected_word"],
                    "selected_candidate_id": item["selected_candidate_id"],
                    "selection_source": item["selection_source"],
                    "selected_word_payload":
                        item["result"].get("selected_word_payload"),
                    "source_manifest_sha256":
                        item["source_manifest_sha256"],
                    "latvian_primary": True,
                    "german_secondary": True,
                    "english_vocabulary_selected": False,
                    "retention_credit_awarded": False,
                    "weekly_state_machine_applied": False,
                    "relationship_state_mutated": False,
                    "counterpart_state_mutated": False,
                },
            )
        if feature_key == "LANGUAGE_RETENTION_CREDIT":
            relation_id = (
                relation_state.get("relations", [{}])[0].get(
                    "relation_id"
                )
                if relation_state.get("relations")
                else ""
            )
            if not relation_id:
                return (
                    "UNKNOWN",
                    {
                        "reason": "relation unavailable for language-retention credit",
                        "credit_from_missing_observation": False,
                        "numeric_retention_score_invented": False,
                    },
                )
            with self.store.connect() as con:
                runtime_row = con.execute(
                    """
                    SELECT local_date
                    FROM relational_runtime_heads
                    WHERE relation_id=?
                    """,
                    (relation_id,),
                ).fetchone()
            if runtime_row is None:
                return (
                    "UNKNOWN",
                    {
                        "reason": "current runtime date unavailable for language-retention credit",
                        "credit_from_missing_observation": False,
                        "numeric_retention_score_invented": False,
                    },
                )
            local_date = str(runtime_row["local_date"])
            item = self.language_retention_credit.latest_evaluation(
                relation_id,
                local_date=local_date,
            )
            if item is None:
                return (
                    "UNKNOWN",
                    {
                        "reason": (
                            "current-day language-retention credit receipt unavailable; "
                            "do not infer credit from display, exposure, plan membership, "
                            "or missing observation"
                        ),
                        "local_date": local_date,
                        "credit_from_missing_observation": False,
                        "credit_from_exposure": False,
                        "credit_from_display": False,
                        "credit_from_plan_membership": False,
                        "numeric_retention_score_invented": False,
                        "weekly_state_machine_applied": False,
                    },
                )
            source_status = str(item["status"])
            runtime_status = (
                "PASS"
                if source_status == "CREDITED"
                else "NO_OP"
                if source_status in {"NO_CREDIT", "NO_OP"}
                else "PARTIAL"
                if source_status in {"PARTIAL", "MISSCOPED"}
                else "UNKNOWN"
            )
            return (
                runtime_status,
                {
                    "evaluation_id": item["evaluation_id"],
                    "local_date": item["local_date"],
                    "result_state": item["result_state"],
                    "retention_status": source_status,
                    "credited_word_count": item["credited_word_count"],
                    "assessed_word_count": item["assessed_word_count"],
                    "word_results": item["result"].get(
                        "word_results",
                        [],
                    ),
                    "source_manifest_sha256":
                        item["source_manifest_sha256"],
                    "credit_requires_demonstrated_performance": True,
                    "credit_from_missing_observation": False,
                    "credit_from_exposure": False,
                    "credit_from_display": False,
                    "credit_from_plan_membership": False,
                    "numeric_retention_score_invented": False,
                    "english_vocabulary_credit_awarded": False,
                    "weekly_state_machine_applied": False,
                    "relationship_state_mutated": False,
                    "counterpart_state_mutated": False,
                },
            )
        if feature_key == "VOCABULARY_WEEKLY_STATE":
            relation_id = (
                relation_state.get("relations", [{}])[0].get(
                    "relation_id"
                )
                if relation_state.get("relations")
                else ""
            )
            if not relation_id:
                return (
                    "UNKNOWN",
                    {
                        "reason": "relation unavailable for weekly vocabulary state",
                        "unrelated_replacement_generated": False,
                        "relationship_state_mutated": False,
                        "counterpart_state_mutated": False,
                    },
                )
            with self.store.connect() as con:
                runtime_row = con.execute(
                    """
                    SELECT local_date
                    FROM relational_runtime_heads
                    WHERE relation_id=?
                    """,
                    (relation_id,),
                ).fetchone()
            if runtime_row is None:
                return (
                    "UNKNOWN",
                    {
                        "reason": "current runtime date unavailable for weekly vocabulary state",
                        "unrelated_replacement_generated": False,
                        "relationship_state_mutated": False,
                        "counterpart_state_mutated": False,
                    },
                )
            local_date = str(runtime_row["local_date"])
            item = self.vocabulary_weekly_state.evaluate(
                relation_id=relation_id,
                local_date=local_date,
                run_context="MORNING",
                state_horizon="runtime-day:" + local_date,
                word_assignment={"source_available": False},
                retention_updates={"source_available": False},
                note="automatic runtime feature dispatch",
                actor="relational-runtime",
            )
            source_status = str(item["status"])
            runtime_status = (
                "PASS"
                if source_status == "ACTIVE"
                else "NO_OP"
                if source_status == "NO_OP"
                else "PARTIAL"
                if source_status in {"PARTIAL", "MISSCOPED"}
                else "UNKNOWN"
            )
            result = item.get("result") or {}
            return (
                runtime_status,
                {
                    "evaluation_id": item["evaluation_id"],
                    "local_date": item["local_date"],
                    "week_key": item["week_key"],
                    "result_state": item["result_state"],
                    "vocabulary_status": source_status,
                    "daily_state": item["daily_state"],
                    "weekly_word_count": item["weekly_word_count"],
                    "today_active_words": result.get(
                        "today_active_words",
                        [],
                    ),
                    "accumulated_weekly_words": result.get(
                        "accumulated_weekly_words",
                        [],
                    ),
                    "source_manifest_sha256":
                        item["source_manifest_sha256"],
                    "deterministic_day_week_rollover": True,
                    "previous_week_state_carried_into_current_week": False,
                    "unrelated_replacement_generated": False,
                    "missing_assignment_fabricated": False,
                    "retention_inferred_from_exposure": False,
                    "word_selection_recomputed": False,
                    "retention_credit_recomputed": False,
                    "relationship_state_mutated": False,
                    "counterpart_state_mutated": False,
                },
            )
        if feature_key == "ETA_R_GIVEN_AFF":
            relation_id = (
                relation_state.get("relations", [{}])[0].get(
                    "relation_id"
                )
                if relation_state.get("relations")
                else ""
            )
            if not relation_id:
                return (
                    "UNKNOWN",
                    {
                        "reason": "relation unavailable for eta_R|Aff transmission metric",
                        "observational_only": True,
                        "r_center_moved_by_metric": False,
                        "same_code_reciprocity_installed": False,
                    },
                )
            try:
                with self.store.connect() as con:
                    row = con.execute(
                        """
                        SELECT evaluation_id,week_key,sample_id,result_state,
                               status,sample_classification,eta_label,numeric_eta,
                               source_manifest_sha256,created_at
                        FROM eta_r_given_aff_evaluations
                        WHERE relation_id=?
                        ORDER BY created_at DESC,evaluation_id DESC
                        LIMIT 1
                        """,
                        (relation_id,),
                    ).fetchone()
            except sqlite3.OperationalError:
                row = None
            if row is None:
                return (
                    "UNKNOWN",
                    {
                        "reason": "eta_R|Aff transmission evaluation unavailable",
                        "observational_only": True,
                        "natural_in_band_samples_only": True,
                        "r_center_moved_by_metric": False,
                        "same_code_reciprocity_installed": False,
                        "hidden_desire_inferred": False,
                    },
                )
            status_value = str(row["status"])
            if status_value in {"FAVORABLE", "OBSERVED"}:
                runtime_status = "PASS"
            elif status_value in {"NO_NEW_TEST", "NO_OP"}:
                runtime_status = "NO_OP"
            elif status_value == "PENDING":
                runtime_status = "PARTIAL"
            else:
                runtime_status = "UNKNOWN"
            return (
                runtime_status,
                {
                    "evaluation_id": row["evaluation_id"],
                    "week_key": row["week_key"],
                    "sample_id": row["sample_id"],
                    "result_state": row["result_state"],
                    "status": status_value,
                    "sample_classification": row["sample_classification"],
                    "eta_r_given_aff_label": row["eta_label"],
                    "numeric_eta_r_given_aff": row["numeric_eta"],
                    "source_manifest_sha256": row["source_manifest_sha256"],
                    "created_at": row["created_at"],
                    "observational_only": True,
                    "natural_in_band_samples_only": True,
                    "favorable_receive_installs_same_code_reciprocity": False,
                    "r_center_moved_by_metric": False,
                    "hidden_desire_inferred": False,
                    "derived_metric_promoted_to_evidence": False,
                },
            )
        if feature_key == "WEEKLY_BAND_CONSOLIDATION":
            relation_id = (
                relation_state.get("relations", [{}])[0].get(
                    "relation_id"
                )
                if relation_state.get("relations")
                else ""
            )
            if not relation_id:
                return (
                    "UNKNOWN",
                    {
                        "reason": "relation unavailable for weekly band consolidation",
                        "relationship_experiment_forbidden": True,
                    },
                )
            try:
                with self.store.connect() as con:
                    row = con.execute(
                        """
                        SELECT evaluation_id,week_key,weekly_objective_id,
                               result_state,status,mode_active,
                               source_manifest_sha256,created_at
                        FROM weekly_band_consolidation_evaluations
                        WHERE relation_id=?
                        ORDER BY created_at DESC,evaluation_id DESC
                        LIMIT 1
                        """,
                        (relation_id,),
                    ).fetchone()
            except sqlite3.OperationalError:
                row = None
            if row is None:
                return (
                    "UNKNOWN",
                    {
                        "reason": "weekly band consolidation evaluation unavailable",
                        "relationship_experiment_forbidden": True,
                        "eta_r_given_aff_computed": False,
                    },
                )
            payload = {
                "evaluation_id": row["evaluation_id"],
                "week_key": row["week_key"],
                "weekly_objective_id": row["weekly_objective_id"],
                "result_state": row["result_state"],
                "mode_active": (
                    None
                    if row["mode_active"] is None
                    else bool(row["mode_active"])
                ),
                "source_manifest_sha256": row["source_manifest_sha256"],
                "created_at": row["created_at"],
                "relationship_experiment_forbidden": True,
                "frontier_probe_forbidden": True,
                "pressure_for_data_forbidden": True,
                "r_elevation_targeted": False,
                "eta_r_given_aff_computed": False,
                "relationship_state_mutated": False,
                "consent_inferred": False,
            }
            if row["status"] == "ACTIVE" and bool(row["mode_active"]):
                return ("PASS", payload)
            if row["status"] == "NO_OP":
                return ("NO_OP", payload)
            return ("UNKNOWN", payload)
        return ("UNKNOWN", {})

    @staticmethod
    def _temporal_instant(
        value: str,
        field: str,
        error_code: str = SENT_REPLY_LATENCY_ERROR,
    ) -> datetime.datetime:
        text = str(value or "").strip()
        if not text:
            raise ValueError(
                f"{error_code}: {field} is required"
            )
        try:
            parsed = datetime.datetime.fromisoformat(
                text.replace("Z", "+00:00")
            )
        except ValueError as exc:
            raise ValueError(
                f"{error_code}: invalid {field}"
            ) from exc
        if parsed.tzinfo is None:
            raise ValueError(
                f"{error_code}: {field} must include timezone"
            )
        return parsed.astimezone(datetime.timezone.utc)

    @staticmethod
    def _conservative_source_tier(*tiers: str) -> str:
        ranks = {"tier1": 1, "tier2": 2, "tier3": 3}
        clean = [str(value or "").strip().lower() for value in tiers]
        if not clean or any(value not in ranks for value in clean):
            return "unknown"
        return max(clean, key=lambda value: ranks[value])

    @staticmethod
    def _sent_reply_sample_item(row: Any) -> dict[str, Any]:
        item = dict(row)
        item["eligible"] = bool(item["eligible"])
        item["metadata"] = _decode(item.pop("metadata_json"), {})
        item["schema"] = SENT_REPLY_LATENCY_SCHEMA
        item["owner"] = "TemporalEngine/LatencyModel"
        return item

    def record_sent_reply_latency(
        self,
        *,
        relation_id: str,
        sent_event_id: str,
        reply_event_id: str,
        channel: str | None = None,
        context_regime: str = "unknown",
        pairing_status: str = "OBSERVED_REPLY_PAIR",
        pairing_basis: str = "explicit_sent_reply_pair",
        eligible: bool = True,
        exclusion_reason: str = "",
        source_use: str | None = None,
        note: str = "",
        actor: str = "system",
    ) -> dict[str, Any]:
        relation_id = str(relation_id or "").strip()
        sent_event_id = str(sent_event_id or "").strip()
        reply_event_id = str(reply_event_id or "").strip()
        context_regime = str(context_regime or "unknown").strip().lower()
        pairing_status = str(
            pairing_status or "OBSERVED_REPLY_PAIR"
        ).strip().upper()
        pairing_basis = str(pairing_basis or "").strip()
        if not relation_id or not sent_event_id or not reply_event_id:
            raise ValueError(
                SENT_REPLY_LATENCY_ERROR
                + ": relation_id, sent_event_id and reply_event_id are required"
            )
        if sent_event_id == reply_event_id:
            raise ValueError(
                SENT_REPLY_LATENCY_ERROR
                + ": sent and reply events must be distinct"
            )
        if pairing_status not in {"OBSERVED_REPLY_PAIR", "AMBIGUOUS"}:
            raise ValueError(
                SENT_REPLY_LATENCY_ERROR
                + ": unsupported pairing_status"
            )
        if not pairing_basis:
            raise ValueError(
                SENT_REPLY_LATENCY_ERROR
                + ": explicit pairing_basis is required"
            )
        self.store.get_relation(relation_id)

        with self.store.connect() as c:
            rows = c.execute(
                """
                SELECT * FROM evidence_events
                WHERE event_id IN (?,?)
                """,
                (sent_event_id, reply_event_id),
            ).fetchall()
            event_map = {
                str(row["event_id"]): row
                for row in rows
            }
            sent = event_map.get(sent_event_id)
            reply = event_map.get(reply_event_id)
            if sent is None:
                raise KeyError(sent_event_id)
            if reply is None:
                raise KeyError(reply_event_id)
            if (
                str(sent["relation_id"]) != relation_id
                or str(reply["relation_id"]) != relation_id
            ):
                raise ValueError(
                    SENT_REPLY_LATENCY_ERROR
                    + ": paired evidence belongs to another relation"
                )

            existing = c.execute(
                """
                SELECT * FROM relational_sent_reply_latency_samples
                WHERE relation_id=? AND sent_event_id=? AND reply_event_id=?
                """,
                (relation_id, sent_event_id, reply_event_id),
            ).fetchone()
            if existing is not None:
                item = self._sent_reply_sample_item(existing)
                item["deduplicated"] = True
                return item

            sent_channel = str(sent["channel"] or "").strip()
            reply_channel = str(reply["channel"] or "").strip()
            resolved_channel = str(channel or "").strip()
            if not resolved_channel:
                if sent_channel and sent_channel == reply_channel:
                    resolved_channel = sent_channel
                elif sent_channel or reply_channel:
                    raise ValueError(
                        SENT_REPLY_LATENCY_ERROR
                        + ": channel ambiguity requires an explicit channel"
                    )
            sent_actor = str(sent["actor_person_id"] or "").strip()
            sent_target = str(sent["target_person_id"] or "").strip()
            reply_actor = str(reply["actor_person_id"] or "").strip()
            reply_target = str(reply["target_person_id"] or "").strip()
            if (
                sent_actor
                and sent_target
                and reply_actor
                and reply_target
                and (
                    sent_actor != reply_target
                    or sent_target != reply_actor
                )
            ):
                raise ValueError(
                    SENT_REPLY_LATENCY_ERROR
                    + ": event direction does not form a reply pair"
                )

            sent_time = self._temporal_instant(
                str(sent["event_time"]), "sent EventTime"
            )
            reply_time = self._temporal_instant(
                str(reply["event_time"]), "reply EventTime"
            )
            if reply_time < sent_time:
                raise ValueError(
                    SENT_REPLY_LATENCY_ERROR
                    + ": reply EventTime precedes sent EventTime"
                )
            gross_elapsed_seconds = (
                reply_time - sent_time
            ).total_seconds()
            effective_eligible = bool(eligible)
            status = "ELIGIBLE"
            exclusion = str(exclusion_reason or "").strip() or None
            latency_seconds: float | None = float(
                gross_elapsed_seconds
            )
            if pairing_status == "AMBIGUOUS":
                effective_eligible = False
                status = "UNKNOWN"
                latency_seconds = None
                exclusion = exclusion or "ambiguous_reply_pair"
            elif not effective_eligible:
                status = "EXCLUDED"
                latency_seconds = None
                exclusion = exclusion or "explicitly_excluded"

            sent_tier = str(sent["source_tier"] or "").strip().lower()
            reply_tier = str(reply["source_tier"] or "").strip().lower()
            derived_tier = self._conservative_source_tier(
                sent_tier, reply_tier
            )
            sent_available = self._temporal_instant(
                str(sent["available_to_engine_at"]),
                "sent AvailableToEngineAt",
            )
            reply_available = self._temporal_instant(
                str(reply["available_to_engine_at"]),
                "reply AvailableToEngineAt",
            )
            observed_at = max(
                sent_available,
                reply_available,
            ).isoformat()
            sample_id = "rel-sent-reply-" + uuid.uuid4().hex
            generic_sample_id = sample_id + "-temporal"
            metadata = {
                "source_schema": "LT-GE-TEMPORAL-LEARNING-1.2",
                "source_capability": "CAP-073",
                "source_artifact": "GE_Temporal_Learning.json",
                "sent_source": {
                    "source_kind": str(sent["source_kind"]),
                    "source_ref": str(sent["source_ref"]),
                    "source_revision_id": str(
                        sent["source_revision_id"]
                    ),
                    "evidence_unit_id": str(
                        sent["evidence_unit_id"]
                    ),
                    "event_origin": str(sent["event_origin"]),
                    "available_to_engine_at": str(
                        sent["available_to_engine_at"]
                    ),
                },
                "reply_source": {
                    "source_kind": str(reply["source_kind"]),
                    "source_ref": str(reply["source_ref"]),
                    "source_revision_id": str(
                        reply["source_revision_id"]
                    ),
                    "evidence_unit_id": str(
                        reply["evidence_unit_id"]
                    ),
                    "event_origin": str(reply["event_origin"]),
                    "available_to_engine_at": str(
                        reply["available_to_engine_at"]
                    ),
                },
                "raw_evidence_mutated": False,
                "source_tier_upgraded": False,
                "seen_timestamp_consumed": False,
                "post_view_model_mutated": False,
                "intent_inferred": False,
                "availability_censoring_applied": False,
                "sleep_window_inferred": False,
                "work_or_training_regime_applied": False,
                "travel_regime_applied": False,
                "generic_temporal_sample_id": generic_sample_id,
                "generic_temporal_projection": True,
            }
            c.execute(
                """
                INSERT INTO relational_sent_reply_latency_samples(
                    sample_id,relation_id,sent_event_id,reply_event_id,
                    channel,context_regime,pairing_status,pairing_basis,
                    sent_at,reply_at,gross_elapsed_seconds,latency_seconds,
                    eligible,status,exclusion_reason,sent_source_tier,
                    reply_source_tier,derived_source_tier,source_use,
                    observed_at,note,metadata_json,created_at
                ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                """,
                (
                    sample_id,
                    relation_id,
                    sent_event_id,
                    reply_event_id,
                    resolved_channel or None,
                    context_regime,
                    pairing_status,
                    pairing_basis,
                    str(sent["event_time"]),
                    str(reply["event_time"]),
                    float(gross_elapsed_seconds),
                    latency_seconds,
                    1 if effective_eligible else 0,
                    status,
                    exclusion,
                    sent_tier,
                    reply_tier,
                    derived_tier,
                    str(source_use or "").strip() or None,
                    observed_at,
                    str(note or "").strip()[:8000],
                    _json(metadata),
                    utcnow(),
                ),
            )
            c.execute(
                """
                INSERT INTO relational_temporal_samples(
                    sample_id,relation_id,event_id,channel,
                    context_regime,sample_kind,sample_seconds,
                    eligible,exclusion_reason,observed_at,created_at
                ) VALUES(?,?,?,?,?,?,?,?,?,?,?)
                """,
                (
                    generic_sample_id,
                    relation_id,
                    reply_event_id,
                    resolved_channel or None,
                    context_regime,
                    "sent_to_reply_latency",
                    latency_seconds,
                    1 if effective_eligible else 0,
                    exclusion,
                    observed_at,
                    utcnow(),
                ),
            )
            self.store._audit(
                c,
                relation_id,
                "SENT_REPLY_LATENCY_RECORDED",
                "temporal_sent_reply_latency",
                sample_id,
                actor=actor,
                payload={
                    "sent_event_id": sent_event_id,
                    "reply_event_id": reply_event_id,
                    "pairing_status": pairing_status,
                    "eligible": effective_eligible,
                    "latency_seconds": latency_seconds,
                    "derived_source_tier": derived_tier,
                    "raw_evidence_mutated": False,
                },
            )
            row = c.execute(
                """
                SELECT * FROM relational_sent_reply_latency_samples
                WHERE sample_id=?
                """,
                (sample_id,),
            ).fetchone()

        item = self._sent_reply_sample_item(row)
        item["deduplicated"] = False
        return item

    def list_sent_reply_latency_samples(
        self,
        relation_id: str,
        *,
        channel: str | None = None,
        context_regime: str | None = None,
        eligible_only: bool = False,
        limit: int = 200,
    ) -> list[dict[str, Any]]:
        self.store.get_relation(relation_id)
        where = ["relation_id=?"]
        params: list[Any] = [str(relation_id).strip()]
        if channel:
            where.append("channel=?")
            params.append(str(channel).strip())
        if context_regime:
            where.append("context_regime=?")
            params.append(str(context_regime).strip().lower())
        if eligible_only:
            where.append("eligible=1")
        params.append(max(1, min(1000, int(limit))))
        with self.store.connect() as c:
            rows = c.execute(
                f"""
                SELECT * FROM relational_sent_reply_latency_samples
                WHERE {" AND ".join(where)}
                ORDER BY observed_at,sample_id
                LIMIT ?
                """,
                tuple(params),
            ).fetchall()
        return [
            self._sent_reply_sample_item(row)
            for row in rows
        ]

    def sent_reply_latency_model(
        self,
        relation_id: str,
        *,
        channel: str | None = None,
        context_regime: str | None = None,
    ) -> dict[str, Any]:
        samples = self.list_sent_reply_latency_samples(
            relation_id,
            channel=channel,
            context_regime=context_regime,
            eligible_only=True,
            limit=1000,
        )
        values = sorted(
            float(item["latency_seconds"])
            for item in samples
            if item.get("latency_seconds") is not None
        )
        tier_counts: dict[str, int] = {}
        for item in samples:
            key = str(
                item.get("derived_source_tier") or "unknown"
            )
            tier_counts[key] = tier_counts.get(key, 0) + 1
        if not values:
            return {
                "schema": SENT_REPLY_LATENCY_SCHEMA,
                "owner": "TemporalEngine/LatencyModel",
                "relation_id": relation_id,
                "sample_kind": "sent_to_reply_latency",
                "n": 0,
                "status": "UNKNOWN",
                "source_status":
                    "GROWING_CONTEXTUAL_SAMPLE_SET_DO_NOT_MERGE_WITH_POST_VIEW",
                "median_seconds": None,
                "observed_range_seconds": None,
                "stable_window": "UNRESOLVED",
                "provisional": True,
                "channel": channel,
                "context_regime": context_regime,
                "source_tier_counts": {},
                "post_view_samples_merged": False,
                "seen_timestamp_consumed": False,
                "gross_elapsed_without_eligibility_is_latency": False,
                "intent_inferred_from_latency": False,
                "timing_overrides_gates": False,
            }
        n = len(values)
        median = (
            values[n // 2]
            if n % 2
            else (
                values[n // 2 - 1] + values[n // 2]
            ) / 2
        )
        return {
            "schema": SENT_REPLY_LATENCY_SCHEMA,
            "owner": "TemporalEngine/LatencyModel",
            "relation_id": relation_id,
            "sample_kind": "sent_to_reply_latency",
            "n": n,
            "status": "PARTIAL",
            "source_status":
                "GROWING_CONTEXTUAL_SAMPLE_SET_DO_NOT_MERGE_WITH_POST_VIEW",
            "median_seconds": median,
            "observed_range_seconds": [
                values[0],
                values[-1],
            ],
            "stable_window": "UNRESOLVED",
            "provisional": True,
            "channel": channel,
            "context_regime": context_regime,
            "source_tier_counts": tier_counts,
            "post_view_samples_merged": False,
            "seen_timestamp_consumed": False,
            "gross_elapsed_without_eligibility_is_latency": False,
            "intent_inferred_from_latency": False,
            "timing_overrides_gates": False,
        }

    @staticmethod
    def _seen_reply_sample_item(row: Any) -> dict[str, Any]:
        item = dict(row)
        item["seen_by"] = _decode(item.pop("seen_by_json"), [])
        item["metadata"] = _decode(item.pop("metadata_json"), {})
        item["schema"] = SEEN_REPLY_LATENCY_SCHEMA
        item["owner"] = "TemporalEngine/LatencyModel"
        return item

    @staticmethod
    def _exact_seen_telemetry(event: Any) -> dict[str, Any]:
        metadata = _decode(event["metadata_json"], {})
        receipts = metadata.get("telegram_read_receipts")
        if not isinstance(receipts, dict):
            raise ValueError(
                SEEN_REPLY_LATENCY_ERROR
                + ": exact message-specific SeenAt telemetry is required"
            )
        seen_at = str(
            receipts.get("earliest_seen_at")
            or metadata.get("telegram_seen_at")
            or ""
        ).strip()
        precision = str(
            receipts.get("earliest_seen_precision") or ""
        ).strip()
        if (
            not seen_at
            or receipts.get("exact_message_seen") is not True
            or receipts.get("message_specific") is not True
            or receipts.get("presence_derived") is not False
            or receipts.get("checkmark_derived") is not False
            or precision != "exact"
        ):
            raise ValueError(
                SEEN_REPLY_LATENCY_ERROR
                + ": SeenAt must be exact message-specific telemetry"
            )
        seen_by = receipts.get("seen_by")
        if not isinstance(seen_by, list):
            seen_by = []
        return {
            "seen_at": seen_at,
            "seen_precision": precision,
            "seen_by": [str(value) for value in seen_by if str(value)],
            "receipt_count": int(receipts.get("receipt_count") or 0),
            "schema": str(receipts.get("schema") or ""),
            "raw": receipts,
        }

    def record_seen_reply_latency(
        self,
        *,
        relation_id: str,
        sent_event_id: str,
        reply_event_id: str,
        channel: str | None = None,
        context_regime: str = "unknown",
        source_use: str | None = None,
        note: str = "",
        actor: str = "system",
    ) -> dict[str, Any]:
        relation_id = str(relation_id or "").strip()
        sent_event_id = str(sent_event_id or "").strip()
        reply_event_id = str(reply_event_id or "").strip()
        context_regime = str(context_regime or "unknown").strip().lower()
        if not relation_id or not sent_event_id or not reply_event_id:
            raise ValueError(
                SEEN_REPLY_LATENCY_ERROR
                + ": relation_id, sent_event_id and reply_event_id are required"
            )
        if sent_event_id == reply_event_id:
            raise ValueError(
                SEEN_REPLY_LATENCY_ERROR
                + ": sent and reply events must be distinct"
            )
        self.store.get_relation(relation_id)

        with self.store.connect() as c:
            rows = c.execute(
                """
                SELECT * FROM evidence_events
                WHERE event_id IN (?,?)
                """,
                (sent_event_id, reply_event_id),
            ).fetchall()
            event_map = {
                str(row["event_id"]): row
                for row in rows
            }
            sent = event_map.get(sent_event_id)
            reply = event_map.get(reply_event_id)
            if sent is None:
                raise KeyError(sent_event_id)
            if reply is None:
                raise KeyError(reply_event_id)
            if (
                str(sent["relation_id"]) != relation_id
                or str(reply["relation_id"]) != relation_id
            ):
                raise ValueError(
                    SEEN_REPLY_LATENCY_ERROR
                    + ": paired evidence belongs to another relation"
                )

            seen = self._exact_seen_telemetry(sent)
            existing = c.execute(
                """
                SELECT * FROM relational_seen_reply_latency_samples
                WHERE relation_id=? AND sent_event_id=? AND reply_event_id=?
                  AND seen_at=?
                """,
                (
                    relation_id,
                    sent_event_id,
                    reply_event_id,
                    seen["seen_at"],
                ),
            ).fetchone()
            if existing is not None:
                item = self._seen_reply_sample_item(existing)
                item["deduplicated"] = True
                return item

            sent_channel = str(sent["channel"] or "").strip()
            reply_channel = str(reply["channel"] or "").strip()
            resolved_channel = str(channel or "").strip()
            if not resolved_channel:
                if sent_channel and sent_channel == reply_channel:
                    resolved_channel = sent_channel
                elif sent_channel or reply_channel:
                    raise ValueError(
                        SEEN_REPLY_LATENCY_ERROR
                        + ": channel ambiguity requires an explicit channel"
                    )
            seen_time = self._temporal_instant(
                seen["seen_at"],
                "SeenAt",
                SEEN_REPLY_LATENCY_ERROR,
            )
            sent_time = self._temporal_instant(
                str(sent["event_time"]),
                "sent EventTime",
                SEEN_REPLY_LATENCY_ERROR,
            )
            reply_time = self._temporal_instant(
                str(reply["event_time"]),
                "reply EventTime",
                SEEN_REPLY_LATENCY_ERROR,
            )
            if seen_time < sent_time:
                raise ValueError(
                    SEEN_REPLY_LATENCY_ERROR
                    + ": SeenAt precedes sent EventTime"
                )
            if reply_time < seen_time:
                raise ValueError(
                    SEEN_REPLY_LATENCY_ERROR
                    + ": reply EventTime precedes SeenAt"
                )
            latency_seconds = (
                reply_time - seen_time
            ).total_seconds()

            sent_actor = str(sent["actor_person_id"] or "").strip()
            sent_target = str(sent["target_person_id"] or "").strip()
            reply_actor = str(reply["actor_person_id"] or "").strip()
            reply_target = str(reply["target_person_id"] or "").strip()
            if (
                sent_actor
                and sent_target
                and reply_actor
                and reply_target
                and (
                    sent_actor != reply_target
                    or sent_target != reply_actor
                )
            ):
                raise ValueError(
                    SEEN_REPLY_LATENCY_ERROR
                    + ": event direction does not form a reply pair"
                )

            sent_tier = str(sent["source_tier"] or "").strip().lower()
            reply_tier = str(reply["source_tier"] or "").strip().lower()
            derived_tier = self._conservative_source_tier(
                sent_tier, reply_tier
            )
            sent_available = self._temporal_instant(
                str(sent["available_to_engine_at"]),
                "sent AvailableToEngineAt",
                SEEN_REPLY_LATENCY_ERROR,
            )
            reply_available = self._temporal_instant(
                str(reply["available_to_engine_at"]),
                "reply AvailableToEngineAt",
                SEEN_REPLY_LATENCY_ERROR,
            )
            observed_at = max(
                sent_available,
                reply_available,
            ).isoformat()
            sample_id = "rel-seen-reply-" + uuid.uuid4().hex
            generic_sample_id = sample_id + "-temporal"
            metadata = {
                "source_schema": "LT-GE-TEMPORAL-LEARNING-1.2",
                "source_capability": "CAP-074",
                "source_artifact": "GE_Temporal_Learning.json",
                "seen_telemetry_schema": seen["schema"],
                "seen_receipt_count": seen["receipt_count"],
                "sent_source": {
                    "source_kind": str(sent["source_kind"]),
                    "source_ref": str(sent["source_ref"]),
                    "source_revision_id": str(
                        sent["source_revision_id"]
                    ),
                    "evidence_unit_id": str(
                        sent["evidence_unit_id"]
                    ),
                    "event_origin": str(sent["event_origin"]),
                    "available_to_engine_at": str(
                        sent["available_to_engine_at"]
                    ),
                },
                "reply_source": {
                    "source_kind": str(reply["source_kind"]),
                    "source_ref": str(reply["source_ref"]),
                    "source_revision_id": str(
                        reply["source_revision_id"]
                    ),
                    "evidence_unit_id": str(
                        reply["evidence_unit_id"]
                    ),
                    "event_origin": str(reply["event_origin"]),
                    "available_to_engine_at": str(
                        reply["available_to_engine_at"]
                    ),
                },
                "message_specific_seen": True,
                "presence_derived_seen": False,
                "checkmark_derived_seen": False,
                "seen_timestamp_inferred": False,
                "raw_evidence_mutated": False,
                "source_tier_upgraded": False,
                "sent_reply_model_mutated": False,
                "intent_inferred": False,
                "availability_censoring_applied": False,
                "sleep_window_inferred": False,
                "work_or_training_regime_applied": False,
                "travel_regime_applied": False,
                "generic_temporal_sample_id": generic_sample_id,
                "generic_temporal_projection": True,
            }
            c.execute(
                """
                INSERT INTO relational_seen_reply_latency_samples(
                    sample_id,relation_id,sent_event_id,reply_event_id,
                    channel,context_regime,seen_at,seen_precision,
                    seen_by_json,reply_at,latency_seconds,status,
                    sent_source_tier,reply_source_tier,derived_source_tier,
                    source_use,observed_at,note,metadata_json,created_at
                ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                """,
                (
                    sample_id,
                    relation_id,
                    sent_event_id,
                    reply_event_id,
                    resolved_channel or None,
                    context_regime,
                    seen["seen_at"],
                    seen["seen_precision"],
                    _json(seen["seen_by"]),
                    str(reply["event_time"]),
                    float(latency_seconds),
                    "ELIGIBLE",
                    sent_tier,
                    reply_tier,
                    derived_tier,
                    str(source_use or "").strip() or None,
                    observed_at,
                    str(note or "").strip()[:8000],
                    _json(metadata),
                    utcnow(),
                ),
            )
            c.execute(
                """
                INSERT INTO relational_temporal_samples(
                    sample_id,relation_id,event_id,channel,
                    context_regime,sample_kind,sample_seconds,
                    eligible,exclusion_reason,observed_at,created_at
                ) VALUES(?,?,?,?,?,?,?,?,?,?,?)
                """,
                (
                    generic_sample_id,
                    relation_id,
                    reply_event_id,
                    resolved_channel or None,
                    context_regime,
                    "post_view_latency",
                    float(latency_seconds),
                    1,
                    None,
                    observed_at,
                    utcnow(),
                ),
            )
            self.store._audit(
                c,
                relation_id,
                "SEEN_REPLY_LATENCY_RECORDED",
                "temporal_seen_reply_latency",
                sample_id,
                actor=actor,
                payload={
                    "sent_event_id": sent_event_id,
                    "reply_event_id": reply_event_id,
                    "seen_at": seen["seen_at"],
                    "latency_seconds": float(latency_seconds),
                    "derived_source_tier": derived_tier,
                    "message_specific_seen": True,
                    "raw_evidence_mutated": False,
                },
            )
            row = c.execute(
                """
                SELECT * FROM relational_seen_reply_latency_samples
                WHERE sample_id=?
                """,
                (sample_id,),
            ).fetchone()
        item = self._seen_reply_sample_item(row)
        item["deduplicated"] = False
        return item

    def list_seen_reply_latency_samples(
        self,
        relation_id: str,
        *,
        channel: str | None = None,
        context_regime: str | None = None,
        limit: int = 200,
    ) -> list[dict[str, Any]]:
        self.store.get_relation(relation_id)
        where = ["relation_id=?"]
        params: list[Any] = [str(relation_id).strip()]
        if channel:
            where.append("channel=?")
            params.append(str(channel).strip())
        if context_regime:
            where.append("context_regime=?")
            params.append(str(context_regime).strip().lower())
        params.append(max(1, min(1000, int(limit))))
        with self.store.connect() as c:
            rows = c.execute(
                f"""
                SELECT * FROM relational_seen_reply_latency_samples
                WHERE {" AND ".join(where)}
                ORDER BY observed_at,sample_id
                LIMIT ?
                """,
                tuple(params),
            ).fetchall()
        return [
            self._seen_reply_sample_item(row)
            for row in rows
        ]

    def seen_reply_latency_model(
        self,
        relation_id: str,
        *,
        channel: str | None = None,
        context_regime: str | None = None,
    ) -> dict[str, Any]:
        samples = self.list_seen_reply_latency_samples(
            relation_id,
            channel=channel,
            context_regime=context_regime,
            limit=1000,
        )
        values = sorted(
            float(item["latency_seconds"])
            for item in samples
        )
        tier_counts: dict[str, int] = {}
        for item in samples:
            key = str(
                item.get("derived_source_tier") or "unknown"
            )
            tier_counts[key] = tier_counts.get(key, 0) + 1
        if not values:
            return {
                "schema": SEEN_REPLY_LATENCY_SCHEMA,
                "owner": "TemporalEngine/LatencyModel",
                "relation_id": relation_id,
                "sample_kind": "post_view_latency",
                "n": 0,
                "status": "UNKNOWN",
                "source_status": "PROVISIONAL_LOW_N",
                "exact_completed_samples_seconds": [],
                "median_seconds": None,
                "observed_range_seconds": None,
                "stable_window": "UNRESOLVED",
                "provisional": True,
                "channel": channel,
                "context_regime": context_regime,
                "source_tier_counts": {},
                "sent_reply_samples_merged": False,
                "presence_derived_seen_allowed": False,
                "checkmark_derived_seen_allowed": False,
                "inferred_seen_timestamp_allowed": False,
                "no_reply_becomes_latency": False,
                "intent_inferred_from_latency": False,
                "timing_overrides_gates": False,
            }
        n = len(values)
        median = (
            values[n // 2]
            if n % 2
            else (
                values[n // 2 - 1] + values[n // 2]
            ) / 2
        )
        return {
            "schema": SEEN_REPLY_LATENCY_SCHEMA,
            "owner": "TemporalEngine/LatencyModel",
            "relation_id": relation_id,
            "sample_kind": "post_view_latency",
            "n": n,
            "status": "PARTIAL",
            "source_status": "PROVISIONAL_LOW_N",
            "exact_completed_samples_seconds": values,
            "median_seconds": median,
            "observed_range_seconds": [
                values[0],
                values[-1],
            ],
            "stable_window": "UNRESOLVED",
            "provisional": True,
            "channel": channel,
            "context_regime": context_regime,
            "source_tier_counts": tier_counts,
            "sent_reply_samples_merged": False,
            "presence_derived_seen_allowed": False,
            "checkmark_derived_seen_allowed": False,
            "inferred_seen_timestamp_allowed": False,
            "no_reply_becomes_latency": False,
            "intent_inferred_from_latency": False,
            "timing_overrides_gates": False,
        }

    @staticmethod
    def _availability_boundary_item(row: Any) -> dict[str, Any]:
        item = dict(row)
        item["metadata"] = _decode(item.pop("metadata_json"), {})
        item["schema"] = AVAILABILITY_CENSORING_SCHEMA
        item["owner"] = "TemporalEngine/AvailabilityModel"
        return item

    @staticmethod
    def _availability_assessment_item(row: Any) -> dict[str, Any]:
        item = dict(row)
        item["censored"] = bool(item["censored"])
        item["latency_eligible"] = bool(item["latency_eligible"])
        item["boundary_ids"] = _decode(
            item.pop("boundary_ids_json"), []
        )
        item["censoring_boundary_ids"] = _decode(
            item.pop("censoring_boundary_ids_json"), []
        )
        item["metadata"] = _decode(item.pop("metadata_json"), {})
        item["schema"] = AVAILABILITY_CENSORING_SCHEMA
        item["owner"] = "TemporalEngine/AvailabilityModel"
        return item

    def record_availability_boundary(
        self,
        *,
        relation_id: str,
        evidence_event_id: str,
        availability_state: str,
        subject_person_id: str | None = None,
        channel: str | None = None,
        boundary_kind: str = "EXPLICIT_AVAILABILITY_BOUNDARY",
        source_use: str | None = None,
        note: str = "",
        actor: str = "system",
    ) -> dict[str, Any]:
        relation_id = str(relation_id or "").strip()
        evidence_event_id = str(evidence_event_id or "").strip()
        state = str(availability_state or "").strip().upper()
        boundary_kind = str(
            boundary_kind or "EXPLICIT_AVAILABILITY_BOUNDARY"
        ).strip().upper()
        if not relation_id or not evidence_event_id:
            raise ValueError(
                AVAILABILITY_CENSORING_ERROR
                + ": relation_id and evidence_event_id are required"
            )
        if state not in {"OPEN", "CLOSED"}:
            raise ValueError(
                AVAILABILITY_CENSORING_ERROR
                + ": availability_state must be OPEN or CLOSED"
            )
        if not boundary_kind:
            raise ValueError(
                AVAILABILITY_CENSORING_ERROR
                + ": boundary_kind is required"
            )

        relation = self.store.get_relation(relation_id)
        with self.store.connect() as c:
            event = c.execute(
                """
                SELECT * FROM evidence_events
                WHERE event_id=?
                """,
                (evidence_event_id,),
            ).fetchone()
            if event is None:
                raise KeyError(evidence_event_id)
            if str(event["relation_id"]) != relation_id:
                raise ValueError(
                    AVAILABILITY_CENSORING_ERROR
                    + ": boundary evidence belongs to another relation"
                )
            subject = str(
                subject_person_id
                or event["actor_person_id"]
                or ""
            ).strip()
            if not subject:
                raise ValueError(
                    AVAILABILITY_CENSORING_ERROR
                    + ": explicit availability subject is required"
                )
            if subject not in {
                str(relation.get("person_a_id") or ""),
                str(relation.get("person_b_id") or ""),
            }:
                raise ValueError(
                    AVAILABILITY_CENSORING_ERROR
                    + ": availability subject is outside the relation"
                )
            event_actor = str(event["actor_person_id"] or "").strip()
            if event_actor and subject != event_actor:
                raise ValueError(
                    AVAILABILITY_CENSORING_ERROR
                    + ": boundary subject conflicts with evidence actor"
                )

            resolved_channel = str(channel or "").strip()
            existing = c.execute(
                """
                SELECT * FROM relational_availability_boundaries
                WHERE relation_id=? AND evidence_event_id=?
                """,
                (relation_id, evidence_event_id),
            ).fetchone()
            if existing is not None:
                item = self._availability_boundary_item(existing)
                if (
                    item["availability_state"] != state
                    or str(item["subject_person_id"]) != subject
                    or str(item["channel"] or "") != resolved_channel
                    or str(item["boundary_kind"]) != boundary_kind
                    or str(item.get("source_use") or "")
                    != str(source_use or "").strip()
                ):
                    raise ValueError(
                        AVAILABILITY_CENSORING_ERROR
                        + ": existing boundary contract conflicts with retry"
                    )
                item["deduplicated"] = True
                return item

            boundary_at = str(event["event_time"])
            observed_at = str(event["available_to_engine_at"])
            self._temporal_instant(
                boundary_at,
                "availability boundary EventTime",
                AVAILABILITY_CENSORING_ERROR,
            )
            self._temporal_instant(
                observed_at,
                "availability boundary AvailableToEngineAt",
                AVAILABILITY_CENSORING_ERROR,
            )
            boundary_id = "rel-availability-" + uuid.uuid4().hex
            metadata = {
                "source_schema": "LT-GE-TEMPORAL-LEARNING-1.2",
                "source_capability": "CAP-075",
                "source_artifact": "GE_Temporal_Learning.json",
                "evidence_source_kind": str(event["source_kind"]),
                "evidence_source_ref": str(event["source_ref"]),
                "evidence_source_revision_id": str(
                    event["source_revision_id"]
                ),
                "evidence_unit_id": str(event["evidence_unit_id"]),
                "event_origin": str(event["event_origin"]),
                "runtime_eligible": bool(event["runtime_eligible"]),
                "classification_requires_explicit_source": True,
                "boundary_time_inferred": False,
                "silence_alone_inferred_unavailable": False,
                "sleep_window_inferred": False,
                "work_training_regime_inferred": False,
                "travel_regime_inferred": False,
                "raw_evidence_mutated": False,
                "source_tier_upgraded": False,
                "intent_inferred": False,
                "timing_overrides_gates": False,
            }
            c.execute(
                """
                INSERT INTO relational_availability_boundaries(
                    boundary_id,relation_id,subject_person_id,
                    evidence_event_id,channel,boundary_at,
                    availability_state,boundary_kind,source_use,
                    source_tier,observed_at,note,metadata_json,created_at
                ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                """,
                (
                    boundary_id,
                    relation_id,
                    subject,
                    evidence_event_id,
                    resolved_channel,
                    boundary_at,
                    state,
                    boundary_kind,
                    str(source_use or "").strip() or None,
                    str(event["source_tier"] or "").strip().lower(),
                    observed_at,
                    str(note or "").strip()[:8000],
                    _json(metadata),
                    utcnow(),
                ),
            )
            self.store._audit(
                c,
                relation_id,
                "AVAILABILITY_BOUNDARY_RECORDED",
                "temporal_availability_boundary",
                boundary_id,
                actor=actor,
                payload={
                    "evidence_event_id": evidence_event_id,
                    "subject_person_id": subject,
                    "availability_state": state,
                    "boundary_at": boundary_at,
                    "channel": resolved_channel or None,
                    "silence_inference_performed": False,
                    "sleep_window_inferred": False,
                },
            )
            row = c.execute(
                """
                SELECT * FROM relational_availability_boundaries
                WHERE boundary_id=?
                """,
                (boundary_id,),
            ).fetchone()
        item = self._availability_boundary_item(row)
        item["deduplicated"] = False
        return item

    def list_availability_boundaries(
        self,
        relation_id: str,
        *,
        subject_person_id: str | None = None,
        channel: str | None = None,
        limit: int = 500,
    ) -> list[dict[str, Any]]:
        self.store.get_relation(relation_id)
        where = ["relation_id=?"]
        params: list[Any] = [str(relation_id).strip()]
        if subject_person_id:
            where.append("subject_person_id=?")
            params.append(str(subject_person_id).strip())
        if channel is not None:
            where.append("channel=?")
            params.append(str(channel).strip())
        params.append(max(1, min(5000, int(limit))))
        with self.store.connect() as c:
            rows = c.execute(
                f"""
                SELECT * FROM relational_availability_boundaries
                WHERE {" AND ".join(where)}
                ORDER BY boundary_at,created_at,boundary_id
                LIMIT ?
                """,
                tuple(params),
            ).fetchall()
        return [
            self._availability_boundary_item(row)
            for row in rows
        ]

    def assess_availability_censoring(
        self,
        *,
        relation_id: str,
        subject_person_id: str,
        interval_start: str,
        interval_end: str,
        knowledge_cutoff: str,
        channel: str | None = None,
        context_regime: str = "unknown",
        actor: str = "system",
    ) -> dict[str, Any]:
        relation_id = str(relation_id or "").strip()
        subject = str(subject_person_id or "").strip()
        context_regime = str(context_regime or "unknown").strip().lower()
        resolved_channel = str(channel or "").strip()
        if not relation_id or not subject:
            raise ValueError(
                AVAILABILITY_CENSORING_ERROR
                + ": relation_id and subject_person_id are required"
            )
        relation = self.store.get_relation(relation_id)
        if subject not in {
            str(relation.get("person_a_id") or ""),
            str(relation.get("person_b_id") or ""),
        }:
            raise ValueError(
                AVAILABILITY_CENSORING_ERROR
                + ": availability subject is outside the relation"
            )

        start_utc = self._temporal_instant(
            interval_start,
            "interval_start",
            AVAILABILITY_CENSORING_ERROR,
        )
        end_utc = self._temporal_instant(
            interval_end,
            "interval_end",
            AVAILABILITY_CENSORING_ERROR,
        )
        cutoff_utc = self._temporal_instant(
            knowledge_cutoff,
            "knowledge_cutoff",
            AVAILABILITY_CENSORING_ERROR,
        )
        if end_utc < start_utc:
            raise ValueError(
                AVAILABILITY_CENSORING_ERROR
                + ": interval_end precedes interval_start"
            )

        with self.store.connect() as c:
            rows = c.execute(
                """
                SELECT b.*,e.available_to_engine_at,e.event_origin,
                       e.runtime_eligible
                FROM relational_availability_boundaries b
                JOIN evidence_events e
                  ON e.event_id=b.evidence_event_id
                WHERE b.relation_id=? AND b.subject_person_id=?
                ORDER BY b.boundary_at,b.created_at,b.boundary_id
                """,
                (relation_id, subject),
            ).fetchall()

            known: list[dict[str, Any]] = []
            for row in rows:
                item = dict(row)
                boundary_channel = str(item.get("channel") or "")
                if resolved_channel:
                    if boundary_channel not in {"", resolved_channel}:
                        continue
                elif boundary_channel:
                    continue
                available_utc = self._temporal_instant(
                    str(item["available_to_engine_at"]),
                    "boundary AvailableToEngineAt",
                    AVAILABILITY_CENSORING_ERROR,
                )
                if available_utc > cutoff_utc:
                    continue
                boundary_utc = self._temporal_instant(
                    str(item["boundary_at"]),
                    "boundary EventTime",
                    AVAILABILITY_CENSORING_ERROR,
                )
                if boundary_utc > end_utc:
                    continue
                item["_boundary_utc"] = boundary_utc
                known.append(item)

            by_time: dict[datetime.datetime, list[dict[str, Any]]] = {}
            for item in known:
                by_time.setdefault(item["_boundary_utc"], []).append(item)

            conflicting_times = [
                moment
                for moment, group in by_time.items()
                if len({
                    str(item["availability_state"])
                    for item in group
                }) > 1
            ]

            status = "UNKNOWN"
            censored = False
            latency_eligible = False
            effective_state_at_start = "UNKNOWN"
            censored_from: str | None = None
            reason = "insufficient_explicit_availability_context"
            censoring_ids: list[str] = []

            if conflicting_times:
                reason = "contradictory_explicit_availability_boundaries"
            else:
                prior_times = [
                    moment
                    for moment in by_time
                    if moment <= start_utc
                ]
                current_state = "UNKNOWN"
                if prior_times:
                    latest_prior = max(prior_times)
                    prior_group = by_time[latest_prior]
                    current_state = str(
                        prior_group[-1]["availability_state"]
                    )
                    effective_state_at_start = current_state

                if current_state == "CLOSED":
                    status = "CENSORED"
                    censored = True
                    latency_eligible = False
                    censored_from = str(interval_start)
                    reason = "explicit_availability_closed_at_interval_start"
                    latest_prior = max(prior_times)
                    censoring_ids.extend(
                        str(item["boundary_id"])
                        for item in by_time[latest_prior]
                        if str(item["availability_state"]) == "CLOSED"
                    )
                else:
                    later_times = sorted(
                        moment
                        for moment in by_time
                        if start_utc < moment <= end_utc
                    )
                    for moment in later_times:
                        group = by_time[moment]
                        state = str(group[-1]["availability_state"])
                        current_state = state
                        if state == "CLOSED":
                            status = "CENSORED"
                            censored = True
                            latency_eligible = False
                            censored_from = str(group[-1]["boundary_at"])
                            reason = "explicit_availability_closure_within_interval"
                            censoring_ids.extend(
                                str(item["boundary_id"])
                                for item in group
                                if str(item["availability_state"]) == "CLOSED"
                            )
                            break

                    if not censored:
                        if effective_state_at_start == "OPEN":
                            status = "UNCENSORED_EXPLICITLY_AVAILABLE"
                            latency_eligible = True
                            reason = "explicit_availability_open_for_interval"
                        else:
                            status = "UNKNOWN"
                            latency_eligible = False
                            reason = (
                                "insufficient_explicit_availability_context"
                            )

            boundary_ids = [
                str(item["boundary_id"])
                for item in known
            ]
            boundary_fingerprint = hashlib.sha256(
                _json(
                    {
                        "relation_id": relation_id,
                        "subject_person_id": subject,
                        "channel": resolved_channel,
                        "interval_start": str(interval_start),
                        "interval_end": str(interval_end),
                        "knowledge_cutoff": str(knowledge_cutoff),
                        "boundaries": [
                            {
                                "boundary_id": str(item["boundary_id"]),
                                "boundary_at": str(item["boundary_at"]),
                                "availability_state": str(
                                    item["availability_state"]
                                ),
                                "source_tier": str(item["source_tier"]),
                                "available_to_engine_at": str(
                                    item["available_to_engine_at"]
                                ),
                            }
                            for item in known
                        ],
                    }
                ).encode("utf-8")
            ).hexdigest()
            derived_tier = (
                self._conservative_source_tier(
                    *[
                        str(item["source_tier"])
                        for item in known
                    ]
                )
                if known
                else "unknown"
            )
            existing = c.execute(
                """
                SELECT * FROM relational_availability_censoring
                WHERE relation_id=? AND subject_person_id=?
                  AND channel=? AND context_regime=?
                  AND interval_start=? AND interval_end=?
                  AND knowledge_cutoff=? AND boundary_fingerprint=?
                """,
                (
                    relation_id,
                    subject,
                    resolved_channel,
                    context_regime,
                    str(interval_start),
                    str(interval_end),
                    str(knowledge_cutoff),
                    boundary_fingerprint,
                ),
            ).fetchone()
            if existing is not None:
                item = self._availability_assessment_item(existing)
                item["deduplicated"] = True
                return item

            assessment_id = (
                "rel-availability-censor-" + uuid.uuid4().hex
            )
            metadata = {
                "source_schema": "LT-GE-TEMPORAL-LEARNING-1.2",
                "source_capability": "CAP-075",
                "source_artifact": "GE_Temporal_Learning.json",
                "source_fixture_use": "CENSOR_LATER_LATENCY_INTERPRETATION",
                "knowledge_cutoff_enforced": True,
                "boundary_event_time_places_state": True,
                "available_to_engine_at_gates_knowledge": True,
                "future_known_boundary_used": False,
                "silence_alone_inferred_unavailable": False,
                "sleep_window_inferred": False,
                "work_training_regime_inferred": False,
                "travel_regime_inferred": False,
                "raw_evidence_mutated": False,
                "source_tier_upgraded": False,
                "intent_inferred": False,
                "timing_overrides_gates": False,
                "availability_proves_willingness": False,
                "availability_proves_relational_contraction": False,
            }
            c.execute(
                """
                INSERT INTO relational_availability_censoring(
                    assessment_id,relation_id,subject_person_id,channel,
                    context_regime,interval_start,interval_end,
                    knowledge_cutoff,status,censored,latency_eligible,
                    effective_state_at_start,censored_from,reason,
                    boundary_ids_json,censoring_boundary_ids_json,
                    boundary_fingerprint,derived_source_tier,
                    metadata_json,created_at
                ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                """,
                (
                    assessment_id,
                    relation_id,
                    subject,
                    resolved_channel,
                    context_regime,
                    str(interval_start),
                    str(interval_end),
                    str(knowledge_cutoff),
                    status,
                    1 if censored else 0,
                    1 if latency_eligible else 0,
                    effective_state_at_start,
                    censored_from,
                    reason,
                    _json(boundary_ids),
                    _json(censoring_ids),
                    boundary_fingerprint,
                    derived_tier,
                    _json(metadata),
                    utcnow(),
                ),
            )
            self.store._audit(
                c,
                relation_id,
                "AVAILABILITY_CENSORING_ASSESSED",
                "temporal_availability_censoring",
                assessment_id,
                actor=actor,
                payload={
                    "subject_person_id": subject,
                    "status": status,
                    "censored": censored,
                    "latency_eligible": latency_eligible,
                    "knowledge_cutoff": str(knowledge_cutoff),
                    "censoring_boundary_ids": censoring_ids,
                    "silence_inference_performed": False,
                    "sleep_window_inferred": False,
                },
            )
            row = c.execute(
                """
                SELECT * FROM relational_availability_censoring
                WHERE assessment_id=?
                """,
                (assessment_id,),
            ).fetchone()

        item = self._availability_assessment_item(row)
        item["deduplicated"] = False
        return item

    def list_availability_censoring_assessments(
        self,
        relation_id: str,
        *,
        subject_person_id: str | None = None,
        limit: int = 500,
    ) -> list[dict[str, Any]]:
        self.store.get_relation(relation_id)
        where = ["relation_id=?"]
        params: list[Any] = [str(relation_id).strip()]
        if subject_person_id:
            where.append("subject_person_id=?")
            params.append(str(subject_person_id).strip())
        params.append(max(1, min(5000, int(limit))))
        with self.store.connect() as c:
            rows = c.execute(
                f"""
                SELECT * FROM relational_availability_censoring
                WHERE {" AND ".join(where)}
                ORDER BY created_at,assessment_id
                LIMIT ?
                """,
                tuple(params),
            ).fetchall()
        return [
            self._availability_assessment_item(row)
            for row in rows
        ]

    @staticmethod
    def _sleep_window_item(row: Any) -> dict[str, Any]:
        item = dict(row)
        item["metadata"] = _decode(item.pop("metadata_json"), {})
        item["schema"] = SLEEP_WINDOW_SCHEMA
        item["owner"] = "TemporalEngine/AvailabilityModel"
        return item

    @staticmethod
    def _sleep_window_assessment_item(row: Any) -> dict[str, Any]:
        item = dict(row)
        item["sleep_context_known"] = bool(item["sleep_context_known"])
        item["gross_elapsed_latency_eligible"] = bool(
            item["gross_elapsed_latency_eligible"]
        )
        item["negative_nonresponse_eligible"] = bool(
            item["negative_nonresponse_eligible"]
        )
        item["branch_resolution_performed"] = bool(
            item["branch_resolution_performed"]
        )
        item["sleep_window_ids"] = _decode(
            item.pop("sleep_window_ids_json"), []
        )
        item["metadata"] = _decode(item.pop("metadata_json"), {})
        item["schema"] = SLEEP_WINDOW_SCHEMA
        item["owner"] = "TemporalEngine/AvailabilityModel"
        return item

    def record_sleep_window(
        self,
        *,
        relation_id: str,
        start_boundary_id: str,
        subject_person_id: str | None = None,
        end_event_id: str | None = None,
        sleep_end_kind: str | None = None,
        channel: str | None = None,
        note: str = "",
        actor: str = "system",
    ) -> dict[str, Any]:
        relation_id = str(relation_id or "").strip()
        start_boundary_id = str(start_boundary_id or "").strip()
        requested_end_event_id = str(end_event_id or "").strip()
        requested_end_kind = str(sleep_end_kind or "").strip().upper()
        if not relation_id or not start_boundary_id:
            raise ValueError(
                SLEEP_WINDOW_ERROR
                + ": relation_id and start_boundary_id are required"
            )

        relation = self.store.get_relation(relation_id)
        allowed_start_kinds = {
            "EXPLICIT_BEDTIME_AVAILABILITY_CLOSURE",
            "EXPLICIT_SLEEP_AVAILABILITY_CLOSURE",
            "EXPLICIT_SLEEP_START",
        }
        allowed_end_kinds = {
            "EXPLICIT_AWAKE_BY_EVENT",
            "EXPLICIT_SLEEP_END",
        }

        with self.store.connect() as c:
            start = c.execute(
                """
                SELECT b.*,e.source_kind,e.source_ref,e.source_revision_id,
                       e.evidence_unit_id,e.event_origin,e.runtime_eligible,
                       e.available_to_engine_at AS event_available_to_engine_at
                FROM relational_availability_boundaries b
                JOIN evidence_events e ON e.event_id=b.evidence_event_id
                WHERE b.boundary_id=? AND b.relation_id=?
                """,
                (start_boundary_id, relation_id),
            ).fetchone()
            if start is None:
                raise KeyError(start_boundary_id)
            start_item = dict(start)
            if str(start_item["availability_state"]) != "CLOSED":
                raise ValueError(
                    SLEEP_WINDOW_ERROR
                    + ": sleep start must reference a CLOSED availability boundary"
                )
            start_kind = str(start_item["boundary_kind"] or "").upper()
            if start_kind not in allowed_start_kinds:
                raise ValueError(
                    SLEEP_WINDOW_ERROR
                    + ": generic availability closure cannot be reclassified as sleep"
                )

            subject = str(
                subject_person_id
                or start_item["subject_person_id"]
                or ""
            ).strip()
            if subject != str(start_item["subject_person_id"]):
                raise ValueError(
                    SLEEP_WINDOW_ERROR
                    + ": sleep subject conflicts with start boundary"
                )
            if subject not in {
                str(relation.get("person_a_id") or ""),
                str(relation.get("person_b_id") or ""),
            }:
                raise ValueError(
                    SLEEP_WINDOW_ERROR
                    + ": sleep subject is outside the relation"
                )

            boundary_channel = str(start_item["channel"] or "")
            resolved_channel = (
                str(channel).strip()
                if channel is not None
                else boundary_channel
            )
            if boundary_channel and resolved_channel != boundary_channel:
                raise ValueError(
                    SLEEP_WINDOW_ERROR
                    + ": sleep channel conflicts with start boundary"
                )

            sleep_start = str(start_item["boundary_at"])
            start_utc = self._temporal_instant(
                sleep_start,
                "sleep start EventTime",
                SLEEP_WINDOW_ERROR,
            )
            start_observed = str(start_item["observed_at"])
            start_observed_utc = self._temporal_instant(
                start_observed,
                "sleep start AvailableToEngineAt",
                SLEEP_WINDOW_ERROR,
            )
            start_tier = str(
                start_item["source_tier"] or "unknown"
            ).strip().lower()

            sleep_end: str | None = None
            end_tier: str | None = None
            knowledge_available_at = start_observed
            status = "OPEN"
            end_metadata: dict[str, Any] = {
                "end_event_id": None,
                "end_source_kind": None,
                "end_source_ref": None,
                "end_source_revision_id": None,
                "end_evidence_unit_id": None,
                "end_event_origin": None,
                "end_runtime_eligible": None,
            }
            if requested_end_event_id:
                if requested_end_kind not in allowed_end_kinds:
                    raise ValueError(
                        SLEEP_WINDOW_ERROR
                        + ": explicit sleep_end_kind is required for end evidence"
                    )
                end = c.execute(
                    """
                    SELECT * FROM evidence_events
                    WHERE event_id=? AND relation_id=?
                    """,
                    (requested_end_event_id, relation_id),
                ).fetchone()
                if end is None:
                    raise KeyError(requested_end_event_id)
                end_item = dict(end)
                event_actor = str(end_item["actor_person_id"] or "").strip()
                if event_actor and event_actor != subject:
                    raise ValueError(
                        SLEEP_WINDOW_ERROR
                        + ": sleep end evidence actor conflicts with subject"
                    )
                sleep_end = str(end_item["event_time"])
                end_utc = self._temporal_instant(
                    sleep_end,
                    "sleep end EventTime",
                    SLEEP_WINDOW_ERROR,
                )
                if end_utc < start_utc:
                    raise ValueError(
                        SLEEP_WINDOW_ERROR
                        + ": sleep end precedes sleep start"
                    )
                end_observed = str(end_item["available_to_engine_at"])
                end_observed_utc = self._temporal_instant(
                    end_observed,
                    "sleep end AvailableToEngineAt",
                    SLEEP_WINDOW_ERROR,
                )
                if end_observed_utc >= start_observed_utc:
                    knowledge_available_at = end_observed
                end_tier = str(
                    end_item["source_tier"] or "unknown"
                ).strip().lower()
                status = "CLOSED"
                end_metadata = {
                    "end_event_id": requested_end_event_id,
                    "end_source_kind": str(end_item["source_kind"]),
                    "end_source_ref": str(end_item["source_ref"]),
                    "end_source_revision_id": str(
                        end_item["source_revision_id"]
                    ),
                    "end_evidence_unit_id": str(
                        end_item["evidence_unit_id"]
                    ),
                    "end_event_origin": str(end_item["event_origin"]),
                    "end_runtime_eligible": bool(
                        end_item["runtime_eligible"]
                    ),
                }
            elif requested_end_kind:
                raise ValueError(
                    SLEEP_WINDOW_ERROR
                    + ": sleep_end_kind requires end_event_id"
                )

            derived_tier = self._conservative_source_tier(
                *(
                    [start_tier, end_tier]
                    if end_tier is not None
                    else [start_tier]
                )
            )
            fingerprint_payload = {
                "relation_id": relation_id,
                "subject_person_id": subject,
                "channel": resolved_channel,
                "start_boundary_id": start_boundary_id,
                "start_event_id": str(start_item["evidence_event_id"]),
                "sleep_start": sleep_start,
                "end_event_id": requested_end_event_id,
                "sleep_end": sleep_end,
                "sleep_end_kind": requested_end_kind or None,
            }
            window_fingerprint = hashlib.sha256(
                _json(fingerprint_payload).encode("utf-8")
            ).hexdigest()
            existing = c.execute(
                """
                SELECT * FROM relational_sleep_windows
                WHERE window_fingerprint=?
                """,
                (window_fingerprint,),
            ).fetchone()
            if existing is not None:
                item = self._sleep_window_item(existing)
                item["deduplicated"] = True
                return item

            sleep_window_id = "rel-sleep-window-" + uuid.uuid4().hex
            metadata = {
                "source_schema": "C04 live trackers",
                "source_capability": "CAP-076",
                "source_kind": "REPEATED-BEHAVIOR",
                "start_source_kind": str(start_item["source_kind"]),
                "start_source_ref": str(start_item["source_ref"]),
                "start_source_revision_id": str(
                    start_item["source_revision_id"]
                ),
                "start_evidence_unit_id": str(
                    start_item["evidence_unit_id"]
                ),
                "start_event_origin": str(start_item["event_origin"]),
                "start_runtime_eligible": bool(
                    start_item["runtime_eligible"]
                ),
                **end_metadata,
                "start_requires_explicit_sleep_classification": True,
                "generic_closed_availability_is_sleep": False,
                "silence_alone_inferred_sleep": False,
                "offline_status_alone_inferred_sleep": False,
                "end_time_is_exact_wake_time": (
                    requested_end_kind == "EXPLICIT_SLEEP_END"
                ),
                "awake_by_event_is_upper_bound_only": (
                    requested_end_kind == "EXPLICIT_AWAKE_BY_EVENT"
                ),
                "raw_evidence_mutated": False,
                "source_tier_upgraded": False,
                "work_training_regime_inferred": False,
                "travel_regime_inferred": False,
                "branch_state_mutated": False,
                "branch_resolution_performed": False,
                "timing_overrides_gates": False,
            }
            c.execute(
                """
                INSERT INTO relational_sleep_windows(
                    sleep_window_id,relation_id,subject_person_id,channel,
                    start_boundary_id,start_event_id,sleep_start,
                    end_event_id,sleep_end,sleep_end_kind,status,
                    start_source_tier,end_source_tier,derived_source_tier,
                    knowledge_available_at,window_fingerprint,note,
                    metadata_json,created_at
                ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                """,
                (
                    sleep_window_id,
                    relation_id,
                    subject,
                    resolved_channel,
                    start_boundary_id,
                    str(start_item["evidence_event_id"]),
                    sleep_start,
                    requested_end_event_id,
                    sleep_end,
                    requested_end_kind or None,
                    status,
                    start_tier,
                    end_tier,
                    derived_tier,
                    knowledge_available_at,
                    window_fingerprint,
                    str(note or "").strip()[:8000],
                    _json(metadata),
                    utcnow(),
                ),
            )
            self.store._audit(
                c,
                relation_id,
                "SLEEP_WINDOW_RECORDED",
                "temporal_sleep_window",
                sleep_window_id,
                actor=actor,
                payload={
                    "subject_person_id": subject,
                    "start_boundary_id": start_boundary_id,
                    "status": status,
                    "sleep_start": sleep_start,
                    "sleep_end": sleep_end,
                    "sleep_end_kind": requested_end_kind or None,
                    "silence_inference_performed": False,
                    "branch_resolution_performed": False,
                },
            )
            row = c.execute(
                """
                SELECT * FROM relational_sleep_windows
                WHERE sleep_window_id=?
                """,
                (sleep_window_id,),
            ).fetchone()
        item = self._sleep_window_item(row)
        item["deduplicated"] = False
        return item

    def list_sleep_windows(
        self,
        relation_id: str,
        *,
        subject_person_id: str | None = None,
        limit: int = 500,
    ) -> list[dict[str, Any]]:
        self.store.get_relation(relation_id)
        where = ["relation_id=?"]
        params: list[Any] = [str(relation_id).strip()]
        if subject_person_id:
            where.append("subject_person_id=?")
            params.append(str(subject_person_id).strip())
        params.append(max(1, min(5000, int(limit))))
        with self.store.connect() as c:
            rows = c.execute(
                f"""
                SELECT * FROM relational_sleep_windows
                WHERE {" AND ".join(where)}
                ORDER BY sleep_start,knowledge_available_at,created_at
                LIMIT ?
                """,
                tuple(params),
            ).fetchall()
        return [self._sleep_window_item(row) for row in rows]

    def assess_sleep_window_for_pending_branch(
        self,
        *,
        relation_id: str,
        subject_person_id: str,
        pending_event_id: str,
        observation_end: str,
        knowledge_cutoff: str,
        channel: str | None = None,
        actor: str = "system",
    ) -> dict[str, Any]:
        relation_id = str(relation_id or "").strip()
        subject = str(subject_person_id or "").strip()
        pending_event_id = str(pending_event_id or "").strip()
        if not relation_id or not subject or not pending_event_id:
            raise ValueError(
                SLEEP_WINDOW_ERROR
                + ": relation_id, subject_person_id, and pending_event_id are required"
            )
        relation = self.store.get_relation(relation_id)
        if subject not in {
            str(relation.get("person_a_id") or ""),
            str(relation.get("person_b_id") or ""),
        }:
            raise ValueError(
                SLEEP_WINDOW_ERROR
                + ": sleep subject is outside the relation"
            )

        end_utc = self._temporal_instant(
            observation_end,
            "observation_end",
            SLEEP_WINDOW_ERROR,
        )
        cutoff_utc = self._temporal_instant(
            knowledge_cutoff,
            "knowledge_cutoff",
            SLEEP_WINDOW_ERROR,
        )
        with self.store.connect() as c:
            pending = c.execute(
                """
                SELECT * FROM evidence_events
                WHERE event_id=? AND relation_id=?
                """,
                (pending_event_id, relation_id),
            ).fetchone()
            if pending is None:
                raise KeyError(pending_event_id)
            pending_item = dict(pending)
            target = str(pending_item["target_person_id"] or "").strip()
            if target != subject:
                raise ValueError(
                    SLEEP_WINDOW_ERROR
                    + ": pending event target must be the sleep subject"
                )
            interval_start = str(pending_item["event_time"])
            start_utc = self._temporal_instant(
                interval_start,
                "pending EventTime",
                SLEEP_WINDOW_ERROR,
            )
            if end_utc < start_utc:
                raise ValueError(
                    SLEEP_WINDOW_ERROR
                    + ": observation_end precedes pending event"
                )
            resolved_channel = (
                str(channel).strip()
                if channel is not None
                else str(pending_item["channel"] or "").strip()
            )

            rows = c.execute(
                """
                SELECT w.*,
                       s.available_to_engine_at AS start_known_at,
                       e.available_to_engine_at AS end_known_at
                FROM relational_sleep_windows w
                JOIN evidence_events s
                  ON s.event_id=w.start_event_id
                LEFT JOIN evidence_events e
                  ON e.event_id=NULLIF(w.end_event_id,'')
                WHERE w.relation_id=? AND w.subject_person_id=?
                ORDER BY w.sleep_start,w.knowledge_available_at,w.created_at
                """,
                (relation_id, subject),
            ).fetchall()
            known: list[dict[str, Any]] = []
            for row in rows:
                item = dict(row)
                window_channel = str(item["channel"] or "")
                if resolved_channel and window_channel not in {
                    "",
                    resolved_channel,
                }:
                    continue
                start_known_utc = self._temporal_instant(
                    str(item["start_known_at"]),
                    "sleep window start AvailableToEngineAt",
                    SLEEP_WINDOW_ERROR,
                )
                if start_known_utc > cutoff_utc:
                    continue
                sleep_start_utc = self._temporal_instant(
                    str(item["sleep_start"]),
                    "sleep window start",
                    SLEEP_WINDOW_ERROR,
                )
                if sleep_start_utc > end_utc:
                    continue
                effective_end_known = False
                if item["end_event_id"]:
                    end_known_utc = self._temporal_instant(
                        str(item["end_known_at"]),
                        "sleep window end AvailableToEngineAt",
                        SLEEP_WINDOW_ERROR,
                    )
                    effective_end_known = end_known_utc <= cutoff_utc
                item["_effective_status"] = (
                    "CLOSED"
                    if item["end_event_id"] and effective_end_known
                    else "OPEN"
                )
                item["_sleep_start_utc"] = sleep_start_utc
                item["_sleep_end_utc"] = (
                    self._temporal_instant(
                        str(item["sleep_end"]),
                        "sleep window end",
                        SLEEP_WINDOW_ERROR,
                    )
                    if item["sleep_end"] and effective_end_known
                    else None
                )
                item["_end_known_for_view"] = effective_end_known
                known.append(item)

            grouped: dict[str, list[dict[str, Any]]] = {}
            for item in known:
                grouped.setdefault(
                    str(item["start_boundary_id"]), []
                ).append(item)

            contradiction = False
            effective: list[dict[str, Any]] = []
            for group in grouped.values():
                closed = [
                    item for item in group
                    if str(item["_effective_status"]) == "CLOSED"
                ]
                distinct_closed_ends = {
                    str(item["sleep_end"])
                    for item in closed
                    if item["sleep_end"]
                }
                if len(distinct_closed_ends) > 1:
                    for item in closed:
                        item["_contradictory"] = True
                    effective.extend(closed)
                    continue
                if closed:
                    effective.append(
                        sorted(
                            closed,
                            key=lambda item: (
                                str(item["knowledge_available_at"]),
                                str(item["created_at"]),
                            ),
                        )[-1]
                    )
                else:
                    effective.append(
                        sorted(
                            group,
                            key=lambda item: (
                                str(item["start_known_at"]),
                                str(item["created_at"]),
                            ),
                        )[-1]
                    )

            overlapping: list[dict[str, Any]] = []
            for item in effective:
                window_start = item["_sleep_start_utc"]
                window_end = item["_sleep_end_utc"]
                if window_start > end_utc:
                    continue
                if window_end is not None and window_end < start_utc:
                    continue
                overlapping.append(item)

            contradiction = any(
                bool(item.get("_contradictory"))
                for item in overlapping
            )
            status = "UNKNOWN_SLEEP_CONTEXT"
            sleep_context_known = False
            reason = "no_explicit_sleep_window_overlaps_pending_interval"
            overlap_start: str | None = None
            overlap_end: str | None = None
            selected_ids: list[str] = []
            selected_for_tier: list[dict[str, Any]] = []

            if contradiction:
                status = "UNKNOWN_SLEEP_CONTEXT"
                reason = "contradictory_explicit_sleep_window_evidence"
                selected_ids = [
                    str(item["sleep_window_id"])
                    for item in overlapping
                    if bool(item.get("_contradictory"))
                ]
                selected_for_tier = [
                    item for item in overlapping
                    if bool(item.get("_contradictory"))
                ]
            elif overlapping:
                status = "CENSORED_BY_EXPLICIT_SLEEP_WINDOW"
                sleep_context_known = True
                reason = (
                    "pending_interval_overlaps_explicit_sleep_window"
                )
                selected_ids = [
                    str(item["sleep_window_id"])
                    for item in overlapping
                ]
                selected_for_tier = overlapping
                overlap_start_dt = min(
                    max(start_utc, item["_sleep_start_utc"])
                    for item in overlapping
                )
                overlap_end_dt = max(
                    min(
                        end_utc,
                        item["_sleep_end_utc"]
                        if item["_sleep_end_utc"] is not None
                        else end_utc,
                    )
                    for item in overlapping
                )
                overlap_start = overlap_start_dt.isoformat()
                overlap_end = overlap_end_dt.isoformat()

            derived_tier = (
                self._conservative_source_tier(
                    *[
                        str(item["derived_source_tier"])
                        for item in selected_for_tier
                    ]
                )
                if selected_for_tier
                else "unknown"
            )
            fingerprint_payload = {
                "relation_id": relation_id,
                "subject_person_id": subject,
                "pending_event_id": pending_event_id,
                "interval_start": interval_start,
                "observation_end": str(observation_end),
                "knowledge_cutoff": str(knowledge_cutoff),
                "channel": resolved_channel,
                "sleep_windows": [
                    {
                        "sleep_window_id": str(item["sleep_window_id"]),
                        "sleep_start": str(item["sleep_start"]),
                        "sleep_end": (
                            str(item["sleep_end"])
                            if item["sleep_end"] is not None
                            else None
                        ),
                        "start_known_at": str(
                            item["start_known_at"]
                        ),
                        "end_known_at": (
                            str(item["end_known_at"])
                            if item["end_known_at"] is not None
                            else None
                        ),
                        "end_known_for_view": bool(
                            item["_end_known_for_view"]
                        ),
                    }
                    for item in selected_for_tier
                ],
                "contradiction": contradiction,
            }
            window_fingerprint = hashlib.sha256(
                _json(fingerprint_payload).encode("utf-8")
            ).hexdigest()
            existing = c.execute(
                """
                SELECT * FROM relational_sleep_window_assessments
                WHERE relation_id=? AND pending_event_id=?
                  AND observation_end=? AND knowledge_cutoff=?
                  AND window_fingerprint=?
                """,
                (
                    relation_id,
                    pending_event_id,
                    str(observation_end),
                    str(knowledge_cutoff),
                    window_fingerprint,
                ),
            ).fetchone()
            if existing is not None:
                item = self._sleep_window_assessment_item(existing)
                item["deduplicated"] = True
                return item

            assessment_id = (
                "rel-sleep-assessment-" + uuid.uuid4().hex
            )
            metadata = {
                "source_schema": "C04 live trackers",
                "source_capability": "CAP-076",
                "source_kind": "REPEATED-BEHAVIOR",
                "pending_source_kind": str(pending_item["source_kind"]),
                "pending_source_ref": str(pending_item["source_ref"]),
                "pending_source_revision_id": str(
                    pending_item["source_revision_id"]
                ),
                "pending_evidence_unit_id": str(
                    pending_item["evidence_unit_id"]
                ),
                "pending_event_origin": str(
                    pending_item["event_origin"]
                ),
                "pending_runtime_eligible": bool(
                    pending_item["runtime_eligible"]
                ),
                "knowledge_cutoff_enforced": True,
                "silence_alone_inferred_sleep": False,
                "offline_status_alone_inferred_sleep": False,
                "generic_closed_availability_is_sleep": False,
                "sleep_overlap_explains_silence": sleep_context_known,
                "gross_elapsed_is_relational_latency": False,
                "negative_nonresponse_inferred": False,
                "branch_state_mutated": False,
                "branch_resolution_performed": False,
                "cross_day_branch_persistence_performed": False,
                "work_training_regime_inferred": False,
                "travel_regime_inferred": False,
                "intent_inferred": False,
                "relational_contraction_inferred": False,
                "boundary_or_consent_gate_changed": False,
                "raw_evidence_mutated": False,
                "source_tier_upgraded": False,
            }
            c.execute(
                """
                INSERT INTO relational_sleep_window_assessments(
                    assessment_id,relation_id,subject_person_id,
                    pending_event_id,channel,interval_start,observation_end,
                    knowledge_cutoff,status,sleep_context_known,
                    gross_elapsed_latency_eligible,
                    negative_nonresponse_eligible,
                    branch_resolution_performed,overlap_start,overlap_end,
                    reason,sleep_window_ids_json,window_fingerprint,
                    derived_source_tier,metadata_json,created_at
                ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                """,
                (
                    assessment_id,
                    relation_id,
                    subject,
                    pending_event_id,
                    resolved_channel,
                    interval_start,
                    str(observation_end),
                    str(knowledge_cutoff),
                    status,
                    1 if sleep_context_known else 0,
                    0,
                    0,
                    0,
                    overlap_start,
                    overlap_end,
                    reason,
                    _json(selected_ids),
                    window_fingerprint,
                    derived_tier,
                    _json(metadata),
                    utcnow(),
                ),
            )
            self.store._audit(
                c,
                relation_id,
                "SLEEP_WINDOW_PENDING_BRANCH_ASSESSED",
                "temporal_sleep_window_assessment",
                assessment_id,
                actor=actor,
                payload={
                    "subject_person_id": subject,
                    "pending_event_id": pending_event_id,
                    "status": status,
                    "sleep_context_known": sleep_context_known,
                    "sleep_window_ids": selected_ids,
                    "branch_resolution_performed": False,
                    "negative_nonresponse_inferred": False,
                },
            )
            row = c.execute(
                """
                SELECT * FROM relational_sleep_window_assessments
                WHERE assessment_id=?
                """,
                (assessment_id,),
            ).fetchone()
        item = self._sleep_window_assessment_item(row)
        item["deduplicated"] = False
        return item

    def list_sleep_window_assessments(
        self,
        relation_id: str,
        *,
        subject_person_id: str | None = None,
        limit: int = 500,
    ) -> list[dict[str, Any]]:
        self.store.get_relation(relation_id)
        where = ["relation_id=?"]
        params: list[Any] = [str(relation_id).strip()]
        if subject_person_id:
            where.append("subject_person_id=?")
            params.append(str(subject_person_id).strip())
        params.append(max(1, min(5000, int(limit))))
        with self.store.connect() as c:
            rows = c.execute(
                f"""
                SELECT * FROM relational_sleep_window_assessments
                WHERE {" AND ".join(where)}
                ORDER BY created_at,assessment_id
                LIMIT ?
                """,
                tuple(params),
            ).fetchall()
        return [
            self._sleep_window_assessment_item(row)
            for row in rows
        ]

    @staticmethod
    def _work_training_regime_item(row: Any) -> dict[str, Any]:
        item = dict(row)
        item["metadata"] = _decode(item.pop("metadata_json"), {})
        item["schema"] = WORK_TRAINING_REGIME_SCHEMA
        item["owner"] = "TemporalEngine/RegimeModel"
        return item

    @staticmethod
    def _work_training_assessment_item(row: Any) -> dict[str, Any]:
        item = dict(row)
        item["regime_context_known"] = bool(
            item["regime_context_known"]
        )
        item["cross_regime_latency_comparison_eligible"] = bool(
            item["cross_regime_latency_comparison_eligible"]
        )
        item["negative_nonresponse_from_timing_eligible"] = bool(
            item["negative_nonresponse_from_timing_eligible"]
        )
        item["availability_censoring_performed"] = bool(
            item["availability_censoring_performed"]
        )
        item["regime_ids"] = _decode(item.pop("regime_ids_json"), [])
        item["metadata"] = _decode(item.pop("metadata_json"), {})
        item["schema"] = WORK_TRAINING_REGIME_SCHEMA
        item["owner"] = "TemporalEngine/RegimeModel"
        return item

    def record_work_training_regime(
        self,
        *,
        relation_id: str,
        start_event_id: str,
        regime_kind: str,
        start_kind: str,
        subject_person_id: str | None = None,
        end_event_id: str | None = None,
        end_kind: str | None = None,
        note: str = "",
        actor: str = "system",
    ) -> dict[str, Any]:
        relation_id = str(relation_id or "").strip()
        start_event_id = str(start_event_id or "").strip()
        regime_kind = str(regime_kind or "").strip().upper()
        start_kind = str(start_kind or "").strip().upper()
        requested_end_event_id = str(end_event_id or "").strip()
        requested_end_kind = str(end_kind or "").strip().upper()
        allowed_kinds = {"WORK", "TRAINING", "WORK_TRAINING"}
        allowed_starts = {
            "WORK": {"EXPLICIT_WORK_START"},
            "TRAINING": {"EXPLICIT_TRAINING_START"},
            "WORK_TRAINING": {"EXPLICIT_WORK_TRAINING_START"},
        }
        allowed_ends = {
            "WORK": {"EXPLICIT_WORK_END"},
            "TRAINING": {"EXPLICIT_TRAINING_END"},
            "WORK_TRAINING": {"EXPLICIT_WORK_TRAINING_END"},
        }
        if not relation_id or not start_event_id:
            raise ValueError(
                WORK_TRAINING_REGIME_ERROR
                + ": relation_id and start_event_id are required"
            )
        if regime_kind not in allowed_kinds:
            raise ValueError(
                WORK_TRAINING_REGIME_ERROR
                + ": regime_kind must be WORK, TRAINING, or WORK_TRAINING"
            )
        if start_kind not in allowed_starts[regime_kind]:
            raise ValueError(
                WORK_TRAINING_REGIME_ERROR
                + ": explicit start_kind does not match regime_kind"
            )

        relation = self.store.get_relation(relation_id)
        with self.store.connect() as c:
            start = c.execute(
                """
                SELECT * FROM evidence_events
                WHERE event_id=? AND relation_id=?
                """,
                (start_event_id, relation_id),
            ).fetchone()
            if start is None:
                raise KeyError(start_event_id)
            start_item = dict(start)
            subject = str(
                subject_person_id
                or start_item["actor_person_id"]
                or ""
            ).strip()
            if not subject:
                raise ValueError(
                    WORK_TRAINING_REGIME_ERROR
                    + ": explicit regime subject is required"
                )
            if subject not in {
                str(relation.get("person_a_id") or ""),
                str(relation.get("person_b_id") or ""),
            }:
                raise ValueError(
                    WORK_TRAINING_REGIME_ERROR
                    + ": regime subject is outside the relation"
                )
            start_actor = str(
                start_item["actor_person_id"] or ""
            ).strip()
            if start_actor and start_actor != subject:
                raise ValueError(
                    WORK_TRAINING_REGIME_ERROR
                    + ": regime start evidence actor conflicts with subject"
                )

            regime_start = str(start_item["event_time"])
            start_utc = self._temporal_instant(
                regime_start,
                "work/training start EventTime",
                WORK_TRAINING_REGIME_ERROR,
            )
            start_observed = str(start_item["available_to_engine_at"])
            start_observed_utc = self._temporal_instant(
                start_observed,
                "work/training start AvailableToEngineAt",
                WORK_TRAINING_REGIME_ERROR,
            )
            start_tier = str(
                start_item["source_tier"] or "unknown"
            ).strip().lower()

            regime_end: str | None = None
            end_tier: str | None = None
            status = "OPEN"
            knowledge_available_at = start_observed
            end_metadata: dict[str, Any] = {
                "end_source_kind": None,
                "end_source_ref": None,
                "end_source_revision_id": None,
                "end_evidence_unit_id": None,
                "end_event_origin": None,
                "end_runtime_eligible": None,
            }
            if requested_end_event_id:
                if requested_end_kind not in allowed_ends[regime_kind]:
                    raise ValueError(
                        WORK_TRAINING_REGIME_ERROR
                        + ": explicit end_kind does not match regime_kind"
                    )
                end = c.execute(
                    """
                    SELECT * FROM evidence_events
                    WHERE event_id=? AND relation_id=?
                    """,
                    (requested_end_event_id, relation_id),
                ).fetchone()
                if end is None:
                    raise KeyError(requested_end_event_id)
                end_item = dict(end)
                end_actor = str(
                    end_item["actor_person_id"] or ""
                ).strip()
                if end_actor and end_actor != subject:
                    raise ValueError(
                        WORK_TRAINING_REGIME_ERROR
                        + ": regime end evidence actor conflicts with subject"
                    )
                regime_end = str(end_item["event_time"])
                end_utc = self._temporal_instant(
                    regime_end,
                    "work/training end EventTime",
                    WORK_TRAINING_REGIME_ERROR,
                )
                if end_utc < start_utc:
                    raise ValueError(
                        WORK_TRAINING_REGIME_ERROR
                        + ": regime end precedes regime start"
                    )
                end_observed = str(end_item["available_to_engine_at"])
                end_observed_utc = self._temporal_instant(
                    end_observed,
                    "work/training end AvailableToEngineAt",
                    WORK_TRAINING_REGIME_ERROR,
                )
                if end_observed_utc >= start_observed_utc:
                    knowledge_available_at = end_observed
                end_tier = str(
                    end_item["source_tier"] or "unknown"
                ).strip().lower()
                status = "CLOSED"
                end_metadata = {
                    "end_source_kind": str(end_item["source_kind"]),
                    "end_source_ref": str(end_item["source_ref"]),
                    "end_source_revision_id": str(
                        end_item["source_revision_id"]
                    ),
                    "end_evidence_unit_id": str(
                        end_item["evidence_unit_id"]
                    ),
                    "end_event_origin": str(end_item["event_origin"]),
                    "end_runtime_eligible": bool(
                        end_item["runtime_eligible"]
                    ),
                }
            elif requested_end_kind:
                raise ValueError(
                    WORK_TRAINING_REGIME_ERROR
                    + ": end_kind requires end_event_id"
                )

            derived_tier = self._conservative_source_tier(
                *(
                    [start_tier, end_tier]
                    if end_tier is not None
                    else [start_tier]
                )
            )
            fingerprint_payload = {
                "relation_id": relation_id,
                "subject_person_id": subject,
                "start_event_id": start_event_id,
                "regime_kind": regime_kind,
                "start_kind": start_kind,
                "regime_start": regime_start,
                "end_event_id": requested_end_event_id,
                "regime_end": regime_end,
                "end_kind": requested_end_kind or None,
            }
            regime_fingerprint = hashlib.sha256(
                _json(fingerprint_payload).encode("utf-8")
            ).hexdigest()
            existing = c.execute(
                """
                SELECT * FROM relational_work_training_regimes
                WHERE regime_fingerprint=?
                """,
                (regime_fingerprint,),
            ).fetchone()
            if existing is not None:
                item = self._work_training_regime_item(existing)
                item["deduplicated"] = True
                return item

            regime_id = "rel-work-training-" + uuid.uuid4().hex
            metadata = {
                "source_schema": "LT-GE-TEMPORAL-LEARNING-1.2",
                "source_artifact": "GE_Temporal_Learning.json",
                "source_capability": "CAP-077",
                "start_source_kind": str(start_item["source_kind"]),
                "start_source_ref": str(start_item["source_ref"]),
                "start_source_revision_id": str(
                    start_item["source_revision_id"]
                ),
                "start_evidence_unit_id": str(
                    start_item["evidence_unit_id"]
                ),
                "start_event_origin": str(start_item["event_origin"]),
                "start_runtime_eligible": bool(
                    start_item["runtime_eligible"]
                ),
                **end_metadata,
                "classification_requires_explicit_schedule_context": True,
                "message_text_auto_classified": False,
                "silence_inferred_work_training": False,
                "work_training_implies_unavailable": False,
                "availability_boundary_created": False,
                "raw_evidence_mutated": False,
                "source_tier_upgraded": False,
                "travel_regime_inferred": False,
                "sleep_window_inferred": False,
                "branch_state_mutated": False,
                "branch_resolution_performed": False,
                "timing_overrides_gates": False,
            }
            c.execute(
                """
                INSERT INTO relational_work_training_regimes(
                    regime_id,relation_id,subject_person_id,start_event_id,
                    regime_kind,start_kind,regime_start,end_event_id,
                    regime_end,end_kind,status,start_source_tier,
                    end_source_tier,derived_source_tier,
                    knowledge_available_at,regime_fingerprint,note,
                    metadata_json,created_at
                ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                """,
                (
                    regime_id,
                    relation_id,
                    subject,
                    start_event_id,
                    regime_kind,
                    start_kind,
                    regime_start,
                    requested_end_event_id,
                    regime_end,
                    requested_end_kind or None,
                    status,
                    start_tier,
                    end_tier,
                    derived_tier,
                    knowledge_available_at,
                    regime_fingerprint,
                    str(note or "").strip()[:8000],
                    _json(metadata),
                    utcnow(),
                ),
            )
            self.store._audit(
                c,
                relation_id,
                "WORK_TRAINING_REGIME_RECORDED",
                "temporal_work_training_regime",
                regime_id,
                actor=actor,
                payload={
                    "subject_person_id": subject,
                    "regime_kind": regime_kind,
                    "status": status,
                    "regime_start": regime_start,
                    "regime_end": regime_end,
                    "availability_boundary_created": False,
                    "branch_resolution_performed": False,
                },
            )
            row = c.execute(
                """
                SELECT * FROM relational_work_training_regimes
                WHERE regime_id=?
                """,
                (regime_id,),
            ).fetchone()
        item = self._work_training_regime_item(row)
        item["deduplicated"] = False
        return item

    def list_work_training_regimes(
        self,
        relation_id: str,
        *,
        subject_person_id: str | None = None,
        limit: int = 500,
    ) -> list[dict[str, Any]]:
        self.store.get_relation(relation_id)
        where = ["relation_id=?"]
        params: list[Any] = [str(relation_id).strip()]
        if subject_person_id:
            where.append("subject_person_id=?")
            params.append(str(subject_person_id).strip())
        params.append(max(1, min(5000, int(limit))))
        with self.store.connect() as c:
            rows = c.execute(
                f"""
                SELECT * FROM relational_work_training_regimes
                WHERE {" AND ".join(where)}
                ORDER BY regime_start,knowledge_available_at,created_at
                LIMIT ?
                """,
                tuple(params),
            ).fetchall()
        return [
            self._work_training_regime_item(row)
            for row in rows
        ]

    def assess_work_training_regime(
        self,
        *,
        relation_id: str,
        subject_person_id: str,
        interval_start: str,
        interval_end: str,
        knowledge_cutoff: str,
        channel: str | None = None,
        actor: str = "system",
    ) -> dict[str, Any]:
        relation_id = str(relation_id or "").strip()
        subject = str(subject_person_id or "").strip()
        resolved_channel = str(channel or "").strip()
        if not relation_id or not subject:
            raise ValueError(
                WORK_TRAINING_REGIME_ERROR
                + ": relation_id and subject_person_id are required"
            )
        relation = self.store.get_relation(relation_id)
        if subject not in {
            str(relation.get("person_a_id") or ""),
            str(relation.get("person_b_id") or ""),
        }:
            raise ValueError(
                WORK_TRAINING_REGIME_ERROR
                + ": regime subject is outside the relation"
            )

        start_utc = self._temporal_instant(
            interval_start,
            "interval_start",
            WORK_TRAINING_REGIME_ERROR,
        )
        end_utc = self._temporal_instant(
            interval_end,
            "interval_end",
            WORK_TRAINING_REGIME_ERROR,
        )
        cutoff_utc = self._temporal_instant(
            knowledge_cutoff,
            "knowledge_cutoff",
            WORK_TRAINING_REGIME_ERROR,
        )
        if end_utc < start_utc:
            raise ValueError(
                WORK_TRAINING_REGIME_ERROR
                + ": interval_end precedes interval_start"
            )

        with self.store.connect() as c:
            rows = c.execute(
                """
                SELECT r.*,
                       s.available_to_engine_at AS start_known_at,
                       e.available_to_engine_at AS end_known_at
                FROM relational_work_training_regimes r
                JOIN evidence_events s
                  ON s.event_id=r.start_event_id
                LEFT JOIN evidence_events e
                  ON e.event_id=NULLIF(r.end_event_id,'')
                WHERE r.relation_id=? AND r.subject_person_id=?
                ORDER BY r.regime_start,r.knowledge_available_at,r.created_at
                """,
                (relation_id, subject),
            ).fetchall()
            known: list[dict[str, Any]] = []
            for row in rows:
                item = dict(row)
                start_known_utc = self._temporal_instant(
                    str(item["start_known_at"]),
                    "regime start AvailableToEngineAt",
                    WORK_TRAINING_REGIME_ERROR,
                )
                if start_known_utc > cutoff_utc:
                    continue
                regime_start_utc = self._temporal_instant(
                    str(item["regime_start"]),
                    "regime start",
                    WORK_TRAINING_REGIME_ERROR,
                )
                if regime_start_utc > end_utc:
                    continue
                effective_end_known = False
                if item["end_event_id"]:
                    end_known_utc = self._temporal_instant(
                        str(item["end_known_at"]),
                        "regime end AvailableToEngineAt",
                        WORK_TRAINING_REGIME_ERROR,
                    )
                    effective_end_known = end_known_utc <= cutoff_utc
                item["_effective_status"] = (
                    "CLOSED"
                    if item["end_event_id"] and effective_end_known
                    else "OPEN"
                )
                item["_regime_start_utc"] = regime_start_utc
                item["_regime_end_utc"] = (
                    self._temporal_instant(
                        str(item["regime_end"]),
                        "regime end",
                        WORK_TRAINING_REGIME_ERROR,
                    )
                    if item["regime_end"] and effective_end_known
                    else None
                )
                item["_end_known_for_view"] = effective_end_known
                known.append(item)

            grouped: dict[str, list[dict[str, Any]]] = {}
            for item in known:
                grouped.setdefault(
                    str(item["start_event_id"]), []
                ).append(item)

            effective: list[dict[str, Any]] = []
            for group in grouped.values():
                closed = [
                    item for item in group
                    if str(item["status"]) == "CLOSED"
                ]
                distinct_closed_ends = {
                    str(item["regime_end"])
                    for item in closed
                    if item["regime_end"]
                }
                if len(distinct_closed_ends) > 1:
                    for item in closed:
                        item["_contradictory"] = True
                    effective.extend(closed)
                    continue
                if closed:
                    effective.append(
                        sorted(
                            closed,
                            key=lambda item: (
                                str(item["knowledge_available_at"]),
                                str(item["created_at"]),
                            ),
                        )[-1]
                    )
                else:
                    effective.append(
                        sorted(
                            group,
                            key=lambda item: (
                                str(item["knowledge_available_at"]),
                                str(item["created_at"]),
                            ),
                        )[-1]
                    )

            overlapping: list[dict[str, Any]] = []
            for item in effective:
                regime_start_utc = item["_regime_start_utc"]
                regime_end_utc = item["_regime_end_utc"]
                if regime_start_utc > end_utc:
                    continue
                if (
                    regime_end_utc is not None
                    and regime_end_utc < start_utc
                ):
                    continue
                overlapping.append(item)

            contradiction = any(
                bool(item.get("_contradictory"))
                for item in overlapping
            )
            status = "UNKNOWN_REGIME_CONTEXT"
            regime_context_known = False
            context_regime = "unknown"
            reason = "no_explicit_work_training_regime_overlaps_interval"
            overlap_start: str | None = None
            overlap_end: str | None = None
            selected: list[dict[str, Any]] = []

            if contradiction:
                reason = "contradictory_explicit_work_training_regime_evidence"
                selected = [
                    item for item in overlapping
                    if bool(item.get("_contradictory"))
                ]
            elif overlapping:
                status = "WORK_TRAINING_REGIME_CONTEXT"
                regime_context_known = True
                selected = overlapping
                kinds = {
                    str(item["regime_kind"])
                    for item in overlapping
                }
                if kinds == {"WORK"}:
                    context_regime = "work"
                elif kinds == {"TRAINING"}:
                    context_regime = "training"
                else:
                    context_regime = "work_training"
                reason = "interval_overlaps_explicit_work_training_regime"
                overlap_start_dt = min(
                    max(start_utc, item["_regime_start_utc"])
                    for item in overlapping
                )
                overlap_end_dt = max(
                    min(
                        end_utc,
                        item["_regime_end_utc"]
                        if item["_regime_end_utc"] is not None
                        else end_utc,
                    )
                    for item in overlapping
                )
                overlap_start = overlap_start_dt.isoformat()
                overlap_end = overlap_end_dt.isoformat()

            selected_ids = [
                str(item["regime_id"])
                for item in selected
            ]
            derived_tier = (
                self._conservative_source_tier(
                    *[
                        str(item["derived_source_tier"])
                        for item in selected
                    ]
                )
                if selected
                else "unknown"
            )
            fingerprint_payload = {
                "relation_id": relation_id,
                "subject_person_id": subject,
                "channel": resolved_channel,
                "interval_start": str(interval_start),
                "interval_end": str(interval_end),
                "knowledge_cutoff": str(knowledge_cutoff),
                "selected_regimes": [
                    {
                        "regime_id": str(item["regime_id"]),
                        "regime_kind": str(item["regime_kind"]),
                        "regime_start": str(item["regime_start"]),
                        "regime_end": (
                            str(item["regime_end"])
                            if item["regime_end"] is not None
                            else None
                        ),
                        "knowledge_available_at": str(
                            item["knowledge_available_at"]
                        ),
                    }
                    for item in selected
                ],
                "contradiction": contradiction,
            }
            regime_fingerprint = hashlib.sha256(
                _json(fingerprint_payload).encode("utf-8")
            ).hexdigest()
            existing = c.execute(
                """
                SELECT * FROM relational_work_training_regime_assessments
                WHERE relation_id=? AND subject_person_id=?
                  AND channel=? AND interval_start=? AND interval_end=?
                  AND knowledge_cutoff=? AND regime_fingerprint=?
                """,
                (
                    relation_id,
                    subject,
                    resolved_channel,
                    str(interval_start),
                    str(interval_end),
                    str(knowledge_cutoff),
                    regime_fingerprint,
                ),
            ).fetchone()
            if existing is not None:
                item = self._work_training_assessment_item(existing)
                item["deduplicated"] = True
                return item

            assessment_id = (
                "rel-work-training-assessment-" + uuid.uuid4().hex
            )
            metadata = {
                "source_schema": "LT-GE-TEMPORAL-LEARNING-1.2",
                "source_artifact": "GE_Temporal_Learning.json",
                "source_capability": "CAP-077",
                "knowledge_cutoff_enforced": True,
                "start_and_end_knowledge_gated_independently": True,
                "future_end_does_not_leak_into_earlier_view": True,
                "schedule_context_required": True,
                "silence_inferred_work_training": False,
                "message_text_auto_classified": False,
                "work_training_implies_unavailable": False,
                "availability_state_inferred": False,
                "availability_boundary_created": False,
                "availability_censoring_performed": False,
                "raw_timing_observation_preserved": True,
                "cross_regime_baseline_comparison_allowed": False,
                "same_regime_analysis_allowed": regime_context_known,
                "negative_nonresponse_inferred_from_timing": False,
                "sleep_window_inferred": False,
                "travel_regime_inferred": False,
                "branch_state_mutated": False,
                "branch_resolution_performed": False,
                "intent_inferred": False,
                "relational_contraction_inferred": False,
                "boundary_or_consent_gate_changed": False,
                "raw_evidence_mutated": False,
                "source_tier_upgraded": False,
            }
            c.execute(
                """
                INSERT INTO relational_work_training_regime_assessments(
                    assessment_id,relation_id,subject_person_id,channel,
                    interval_start,interval_end,knowledge_cutoff,status,
                    regime_context_known,context_regime,
                    cross_regime_latency_comparison_eligible,
                    negative_nonresponse_from_timing_eligible,
                    availability_censoring_performed,
                    overlap_start,overlap_end,reason,regime_ids_json,
                    regime_fingerprint,derived_source_tier,
                    metadata_json,created_at
                ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                """,
                (
                    assessment_id,
                    relation_id,
                    subject,
                    resolved_channel,
                    str(interval_start),
                    str(interval_end),
                    str(knowledge_cutoff),
                    status,
                    1 if regime_context_known else 0,
                    context_regime,
                    0,
                    0,
                    0,
                    overlap_start,
                    overlap_end,
                    reason,
                    _json(selected_ids),
                    regime_fingerprint,
                    derived_tier,
                    _json(metadata),
                    utcnow(),
                ),
            )
            self.store._audit(
                c,
                relation_id,
                "WORK_TRAINING_REGIME_ASSESSED",
                "temporal_work_training_regime_assessment",
                assessment_id,
                actor=actor,
                payload={
                    "subject_person_id": subject,
                    "status": status,
                    "context_regime": context_regime,
                    "regime_ids": selected_ids,
                    "availability_censoring_performed": False,
                    "negative_nonresponse_inferred": False,
                },
            )
            row = c.execute(
                """
                SELECT * FROM relational_work_training_regime_assessments
                WHERE assessment_id=?
                """,
                (assessment_id,),
            ).fetchone()
        item = self._work_training_assessment_item(row)
        item["deduplicated"] = False
        return item

    def list_work_training_regime_assessments(
        self,
        relation_id: str,
        *,
        subject_person_id: str | None = None,
        limit: int = 500,
    ) -> list[dict[str, Any]]:
        self.store.get_relation(relation_id)
        where = ["relation_id=?"]
        params: list[Any] = [str(relation_id).strip()]
        if subject_person_id:
            where.append("subject_person_id=?")
            params.append(str(subject_person_id).strip())
        params.append(max(1, min(5000, int(limit))))
        with self.store.connect() as c:
            rows = c.execute(
                f"""
                SELECT * FROM relational_work_training_regime_assessments
                WHERE {" AND ".join(where)}
                ORDER BY created_at,assessment_id
                LIMIT ?
                """,
                tuple(params),
            ).fetchall()
        return [
            self._work_training_assessment_item(row)
            for row in rows
        ]

    @staticmethod
    def _travel_regime_item(row: Any) -> dict[str, Any]:
        item = dict(row)
        item["metadata"] = _decode(item.pop("metadata_json"), {})
        item["schema"] = TRAVEL_REGIME_SCHEMA
        item["owner"] = "TemporalEngine/RegimeModel"
        return item

    @staticmethod
    def _travel_regime_assessment_item(row: Any) -> dict[str, Any]:
        item = dict(row)
        item["regime_context_known"] = bool(
            item["regime_context_known"]
        )
        item["cross_regime_latency_comparison_eligible"] = bool(
            item["cross_regime_latency_comparison_eligible"]
        )
        item["negative_nonresponse_from_timing_eligible"] = bool(
            item["negative_nonresponse_from_timing_eligible"]
        )
        item["availability_censoring_performed"] = bool(
            item["availability_censoring_performed"]
        )
        item["regime_ids"] = _decode(item.pop("regime_ids_json"), [])
        item["metadata"] = _decode(item.pop("metadata_json"), {})
        item["schema"] = TRAVEL_REGIME_SCHEMA
        item["owner"] = "TemporalEngine/RegimeModel"
        return item

    def record_travel_regime(
        self,
        *,
        relation_id: str,
        start_event_id: str,
        travel_kind: str,
        start_kind: str,
        subject_person_id: str | None = None,
        end_event_id: str | None = None,
        end_kind: str | None = None,
        note: str = "",
        actor: str = "system",
    ) -> dict[str, Any]:
        relation_id = str(relation_id or "").strip()
        start_event_id = str(start_event_id or "").strip()
        travel_kind = str(travel_kind or "").strip().upper()
        start_kind = str(start_kind or "").strip().upper()
        requested_end_event_id = str(end_event_id or "").strip()
        requested_end_kind = str(end_kind or "").strip().upper()
        allowed_kinds = {
            "TRAVEL", "DRIVE", "FERRY", "FLIGHT",
            "RAIL", "BUS", "TRANSIT",
        }
        if not relation_id or not start_event_id:
            raise ValueError(
                TRAVEL_REGIME_ERROR
                + ": relation_id and start_event_id are required"
            )
        if travel_kind not in allowed_kinds:
            raise ValueError(
                TRAVEL_REGIME_ERROR + ": unsupported travel_kind"
            )
        valid_starts = {
            "EXPLICIT_TRAVEL_START",
            "EXPLICIT_" + travel_kind + "_START",
        }
        valid_ends = {
            "EXPLICIT_TRAVEL_END",
            "EXPLICIT_" + travel_kind + "_END",
        }
        if start_kind not in valid_starts:
            raise ValueError(
                TRAVEL_REGIME_ERROR
                + ": explicit start_kind does not match travel_kind"
            )

        relation = self.store.get_relation(relation_id)
        with self.store.connect() as c:
            start = c.execute(
                """
                SELECT * FROM evidence_events
                WHERE event_id=? AND relation_id=?
                """,
                (start_event_id, relation_id),
            ).fetchone()
            if start is None:
                raise KeyError(start_event_id)
            start_item = dict(start)
            subject = str(
                subject_person_id
                or start_item["actor_person_id"]
                or ""
            ).strip()
            if not subject:
                raise ValueError(
                    TRAVEL_REGIME_ERROR
                    + ": explicit travel subject is required"
                )
            if subject not in {
                str(relation.get("person_a_id") or ""),
                str(relation.get("person_b_id") or ""),
            }:
                raise ValueError(
                    TRAVEL_REGIME_ERROR
                    + ": travel subject is outside the relation"
                )
            start_actor = str(
                start_item["actor_person_id"] or ""
            ).strip()
            if start_actor and start_actor != subject:
                raise ValueError(
                    TRAVEL_REGIME_ERROR
                    + ": travel start evidence actor conflicts with subject"
                )

            regime_start = str(start_item["event_time"])
            start_utc = self._temporal_instant(
                regime_start,
                "travel start EventTime",
                TRAVEL_REGIME_ERROR,
            )
            start_observed = str(start_item["available_to_engine_at"])
            start_observed_utc = self._temporal_instant(
                start_observed,
                "travel start AvailableToEngineAt",
                TRAVEL_REGIME_ERROR,
            )
            start_tier = str(
                start_item["source_tier"] or "unknown"
            ).strip().lower()

            regime_end: str | None = None
            end_tier: str | None = None
            status = "OPEN"
            knowledge_available_at = start_observed
            end_metadata: dict[str, Any] = {
                "end_source_kind": None,
                "end_source_ref": None,
                "end_source_revision_id": None,
                "end_evidence_unit_id": None,
                "end_event_origin": None,
                "end_runtime_eligible": None,
            }
            if requested_end_event_id:
                if requested_end_kind not in valid_ends:
                    raise ValueError(
                        TRAVEL_REGIME_ERROR
                        + ": explicit end_kind does not match travel_kind"
                    )
                end = c.execute(
                    """
                    SELECT * FROM evidence_events
                    WHERE event_id=? AND relation_id=?
                    """,
                    (requested_end_event_id, relation_id),
                ).fetchone()
                if end is None:
                    raise KeyError(requested_end_event_id)
                end_item = dict(end)
                end_actor = str(
                    end_item["actor_person_id"] or ""
                ).strip()
                if end_actor and end_actor != subject:
                    raise ValueError(
                        TRAVEL_REGIME_ERROR
                        + ": travel end evidence actor conflicts with subject"
                    )
                regime_end = str(end_item["event_time"])
                end_utc = self._temporal_instant(
                    regime_end,
                    "travel end EventTime",
                    TRAVEL_REGIME_ERROR,
                )
                if end_utc < start_utc:
                    raise ValueError(
                        TRAVEL_REGIME_ERROR
                        + ": travel end precedes travel start"
                    )
                end_observed = str(end_item["available_to_engine_at"])
                end_observed_utc = self._temporal_instant(
                    end_observed,
                    "travel end AvailableToEngineAt",
                    TRAVEL_REGIME_ERROR,
                )
                if end_observed_utc >= start_observed_utc:
                    knowledge_available_at = end_observed
                end_tier = str(
                    end_item["source_tier"] or "unknown"
                ).strip().lower()
                status = "CLOSED"
                end_metadata = {
                    "end_source_kind": str(end_item["source_kind"]),
                    "end_source_ref": str(end_item["source_ref"]),
                    "end_source_revision_id": str(
                        end_item["source_revision_id"]
                    ),
                    "end_evidence_unit_id": str(
                        end_item["evidence_unit_id"]
                    ),
                    "end_event_origin": str(end_item["event_origin"]),
                    "end_runtime_eligible": bool(
                        end_item["runtime_eligible"]
                    ),
                }
            elif requested_end_kind:
                raise ValueError(
                    TRAVEL_REGIME_ERROR
                    + ": end_kind requires end_event_id"
                )

            derived_tier = self._conservative_source_tier(
                *(
                    [start_tier, end_tier]
                    if end_tier is not None
                    else [start_tier]
                )
            )
            fingerprint_payload = {
                "relation_id": relation_id,
                "subject_person_id": subject,
                "start_event_id": start_event_id,
                "travel_kind": travel_kind,
                "start_kind": start_kind,
                "regime_start": regime_start,
                "end_event_id": requested_end_event_id,
                "regime_end": regime_end,
                "end_kind": requested_end_kind or None,
            }
            regime_fingerprint = hashlib.sha256(
                _json(fingerprint_payload).encode("utf-8")
            ).hexdigest()
            existing = c.execute(
                """
                SELECT * FROM relational_travel_regimes
                WHERE regime_fingerprint=?
                """,
                (regime_fingerprint,),
            ).fetchone()
            if existing is not None:
                item = self._travel_regime_item(existing)
                item["deduplicated"] = True
                return item

            regime_id = "rel-travel-" + uuid.uuid4().hex
            metadata = {
                "source_schema": "LT-GE-TEMPORAL-LEARNING-1.2",
                "source_artifact": "GE_Temporal_Learning.json",
                "source_capability": "CAP-078",
                "start_source_kind": str(start_item["source_kind"]),
                "start_source_ref": str(start_item["source_ref"]),
                "start_source_revision_id": str(
                    start_item["source_revision_id"]
                ),
                "start_evidence_unit_id": str(
                    start_item["evidence_unit_id"]
                ),
                "start_event_origin": str(start_item["event_origin"]),
                "start_runtime_eligible": bool(
                    start_item["runtime_eligible"]
                ),
                **end_metadata,
                "classification_requires_explicit_travel_context": True,
                "message_text_auto_classified": False,
                "silence_inferred_travel": False,
                "travel_implies_unavailable": False,
                "availability_boundary_created": False,
                "timezone_shift_inferred": False,
                "destination_timezone_inferred": False,
                "source_timestamp_offsets_preserved": True,
                "raw_evidence_mutated": False,
                "source_tier_upgraded": False,
                "work_training_regime_inferred": False,
                "sleep_window_inferred": False,
                "branch_state_mutated": False,
                "branch_resolution_performed": False,
                "timing_overrides_gates": False,
            }
            c.execute(
                """
                INSERT INTO relational_travel_regimes(
                    regime_id,relation_id,subject_person_id,start_event_id,
                    travel_kind,start_kind,regime_start,end_event_id,
                    regime_end,end_kind,status,start_source_tier,
                    end_source_tier,derived_source_tier,
                    knowledge_available_at,regime_fingerprint,note,
                    metadata_json,created_at
                ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                """,
                (
                    regime_id,
                    relation_id,
                    subject,
                    start_event_id,
                    travel_kind,
                    start_kind,
                    regime_start,
                    requested_end_event_id,
                    regime_end,
                    requested_end_kind or None,
                    status,
                    start_tier,
                    end_tier,
                    derived_tier,
                    knowledge_available_at,
                    regime_fingerprint,
                    str(note or "").strip()[:8000],
                    _json(metadata),
                    utcnow(),
                ),
            )
            self.store._audit(
                c,
                relation_id,
                "TRAVEL_REGIME_RECORDED",
                "temporal_travel_regime",
                regime_id,
                actor=actor,
                payload={
                    "subject_person_id": subject,
                    "travel_kind": travel_kind,
                    "status": status,
                    "regime_start": regime_start,
                    "regime_end": regime_end,
                    "availability_boundary_created": False,
                    "timezone_shift_inferred": False,
                    "branch_resolution_performed": False,
                },
            )
            row = c.execute(
                """
                SELECT * FROM relational_travel_regimes
                WHERE regime_id=?
                """,
                (regime_id,),
            ).fetchone()
        item = self._travel_regime_item(row)
        item["deduplicated"] = False
        return item

    def list_travel_regimes(
        self,
        relation_id: str,
        *,
        subject_person_id: str | None = None,
        limit: int = 500,
    ) -> list[dict[str, Any]]:
        self.store.get_relation(relation_id)
        where = ["relation_id=?"]
        params: list[Any] = [str(relation_id).strip()]
        if subject_person_id:
            where.append("subject_person_id=?")
            params.append(str(subject_person_id).strip())
        params.append(max(1, min(5000, int(limit))))
        with self.store.connect() as c:
            rows = c.execute(
                f"""
                SELECT * FROM relational_travel_regimes
                WHERE {" AND ".join(where)}
                ORDER BY regime_start,knowledge_available_at,created_at
                LIMIT ?
                """,
                tuple(params),
            ).fetchall()
        return [self._travel_regime_item(row) for row in rows]

    def assess_travel_regime(
        self,
        *,
        relation_id: str,
        subject_person_id: str,
        interval_start: str,
        interval_end: str,
        knowledge_cutoff: str,
        channel: str | None = None,
        actor: str = "system",
    ) -> dict[str, Any]:
        relation_id = str(relation_id or "").strip()
        subject = str(subject_person_id or "").strip()
        resolved_channel = str(channel or "").strip()
        if not relation_id or not subject:
            raise ValueError(
                TRAVEL_REGIME_ERROR
                + ": relation_id and subject_person_id are required"
            )
        relation = self.store.get_relation(relation_id)
        if subject not in {
            str(relation.get("person_a_id") or ""),
            str(relation.get("person_b_id") or ""),
        }:
            raise ValueError(
                TRAVEL_REGIME_ERROR
                + ": travel subject is outside the relation"
            )

        start_utc = self._temporal_instant(
            interval_start,
            "interval_start",
            TRAVEL_REGIME_ERROR,
        )
        end_utc = self._temporal_instant(
            interval_end,
            "interval_end",
            TRAVEL_REGIME_ERROR,
        )
        cutoff_utc = self._temporal_instant(
            knowledge_cutoff,
            "knowledge_cutoff",
            TRAVEL_REGIME_ERROR,
        )
        if end_utc < start_utc:
            raise ValueError(
                TRAVEL_REGIME_ERROR
                + ": interval_end precedes interval_start"
            )

        with self.store.connect() as c:
            rows = c.execute(
                """
                SELECT r.*,
                       s.available_to_engine_at AS start_known_at,
                       e.available_to_engine_at AS end_known_at
                FROM relational_travel_regimes r
                JOIN evidence_events s
                  ON s.event_id=r.start_event_id
                LEFT JOIN evidence_events e
                  ON e.event_id=NULLIF(r.end_event_id,'')
                WHERE r.relation_id=? AND r.subject_person_id=?
                ORDER BY r.regime_start,r.knowledge_available_at,r.created_at
                """,
                (relation_id, subject),
            ).fetchall()
            known: list[dict[str, Any]] = []
            for row in rows:
                item = dict(row)
                start_known_utc = self._temporal_instant(
                    str(item["start_known_at"]),
                    "travel start AvailableToEngineAt",
                    TRAVEL_REGIME_ERROR,
                )
                if start_known_utc > cutoff_utc:
                    continue
                regime_start_utc = self._temporal_instant(
                    str(item["regime_start"]),
                    "travel start",
                    TRAVEL_REGIME_ERROR,
                )
                if regime_start_utc > end_utc:
                    continue
                effective_end_known = False
                if item["end_event_id"]:
                    end_known_utc = self._temporal_instant(
                        str(item["end_known_at"]),
                        "travel end AvailableToEngineAt",
                        TRAVEL_REGIME_ERROR,
                    )
                    effective_end_known = end_known_utc <= cutoff_utc
                item["_effective_status"] = (
                    "CLOSED"
                    if item["end_event_id"] and effective_end_known
                    else "OPEN"
                )
                item["_regime_start_utc"] = regime_start_utc
                item["_regime_end_utc"] = (
                    self._temporal_instant(
                        str(item["regime_end"]),
                        "travel end",
                        TRAVEL_REGIME_ERROR,
                    )
                    if item["regime_end"] and effective_end_known
                    else None
                )
                item["_end_known_for_view"] = effective_end_known
                known.append(item)

            grouped: dict[str, list[dict[str, Any]]] = {}
            for item in known:
                grouped.setdefault(
                    str(item["start_event_id"]), []
                ).append(item)

            effective: list[dict[str, Any]] = []
            for group in grouped.values():
                closed = [
                    item for item in group
                    if str(item["_effective_status"]) == "CLOSED"
                ]
                distinct_closed_ends = {
                    str(item["regime_end"])
                    for item in closed
                    if item["regime_end"]
                }
                if len(distinct_closed_ends) > 1:
                    for item in closed:
                        item["_contradictory"] = True
                    effective.extend(closed)
                    continue
                if closed:
                    effective.append(
                        sorted(
                            closed,
                            key=lambda item: (
                                str(item["knowledge_available_at"]),
                                str(item["created_at"]),
                            ),
                        )[-1]
                    )
                else:
                    open_versions = [
                        item for item in group
                        if not str(item["end_event_id"] or "").strip()
                    ]
                    candidates = open_versions or group
                    effective.append(
                        sorted(
                            candidates,
                            key=lambda item: (
                                str(item["start_known_at"]),
                                str(item["created_at"]),
                            ),
                        )[-1]
                    )

            overlapping: list[dict[str, Any]] = []
            for item in effective:
                regime_start_utc = item["_regime_start_utc"]
                regime_end_utc = item["_regime_end_utc"]
                if regime_start_utc > end_utc:
                    continue
                if (
                    regime_end_utc is not None
                    and regime_end_utc < start_utc
                ):
                    continue
                overlapping.append(item)

            contradiction = any(
                bool(item.get("_contradictory"))
                for item in overlapping
            )
            status = "UNKNOWN_TRAVEL_CONTEXT"
            regime_context_known = False
            context_regime = "unknown"
            reason = "no_explicit_travel_regime_overlaps_interval"
            overlap_start: str | None = None
            overlap_end: str | None = None
            selected: list[dict[str, Any]] = []

            if contradiction:
                reason = "contradictory_explicit_travel_regime_evidence"
                selected = [
                    item for item in overlapping
                    if bool(item.get("_contradictory"))
                ]
            elif overlapping:
                status = "TRAVEL_REGIME_CONTEXT"
                regime_context_known = True
                selected = overlapping
                kinds = {
                    str(item["travel_kind"]).lower()
                    for item in overlapping
                }
                context_regime = (
                    "travel_" + next(iter(kinds))
                    if len(kinds) == 1
                    else "travel_multimodal"
                )
                reason = "interval_overlaps_explicit_travel_regime"
                overlap_start_dt = min(
                    max(start_utc, item["_regime_start_utc"])
                    for item in overlapping
                )
                overlap_end_dt = max(
                    min(
                        end_utc,
                        item["_regime_end_utc"]
                        if item["_regime_end_utc"] is not None
                        else end_utc,
                    )
                    for item in overlapping
                )
                overlap_start = overlap_start_dt.isoformat()
                overlap_end = overlap_end_dt.isoformat()

            selected_ids = [
                str(item["regime_id"])
                for item in selected
            ]
            derived_tier = (
                self._conservative_source_tier(
                    *[
                        str(item["derived_source_tier"])
                        for item in selected
                    ]
                )
                if selected
                else "unknown"
            )
            fingerprint_payload = {
                "relation_id": relation_id,
                "subject_person_id": subject,
                "channel": resolved_channel,
                "interval_start": str(interval_start),
                "interval_end": str(interval_end),
                "knowledge_cutoff": str(knowledge_cutoff),
                "selected_regimes": [
                    {
                        "regime_id": str(item["regime_id"]),
                        "travel_kind": str(item["travel_kind"]),
                        "regime_start": str(item["regime_start"]),
                        "regime_end": (
                            str(item["regime_end"])
                            if item["regime_end"] is not None
                            else None
                        ),
                        "start_known_at": str(item["start_known_at"]),
                        "end_known_at": (
                            str(item["end_known_at"])
                            if item["end_known_at"] is not None
                            else None
                        ),
                        "end_known_for_view": bool(
                            item["_end_known_for_view"]
                        ),
                    }
                    for item in selected
                ],
                "contradiction": contradiction,
            }
            regime_fingerprint = hashlib.sha256(
                _json(fingerprint_payload).encode("utf-8")
            ).hexdigest()
            existing = c.execute(
                """
                SELECT * FROM relational_travel_regime_assessments
                WHERE relation_id=? AND subject_person_id=?
                  AND channel=? AND interval_start=? AND interval_end=?
                  AND knowledge_cutoff=? AND regime_fingerprint=?
                """,
                (
                    relation_id,
                    subject,
                    resolved_channel,
                    str(interval_start),
                    str(interval_end),
                    str(knowledge_cutoff),
                    regime_fingerprint,
                ),
            ).fetchone()
            if existing is not None:
                item = self._travel_regime_assessment_item(existing)
                item["deduplicated"] = True
                return item

            assessment_id = (
                "rel-travel-assessment-" + uuid.uuid4().hex
            )
            metadata = {
                "source_schema": "LT-GE-TEMPORAL-LEARNING-1.2",
                "source_artifact": "GE_Temporal_Learning.json",
                "source_capability": "CAP-078",
                "knowledge_cutoff_enforced": True,
                "start_and_end_knowledge_gated_independently": True,
                "future_end_does_not_leak_into_earlier_view": True,
                "open_version_preferred_before_end_known": True,
                "travel_context_required": True,
                "message_text_auto_classified": False,
                "silence_inferred_travel": False,
                "travel_implies_unavailable": False,
                "availability_state_inferred": False,
                "availability_boundary_created": False,
                "availability_censoring_performed": False,
                "timezone_shift_inferred": False,
                "destination_timezone_inferred": False,
                "source_timestamp_offsets_preserved": True,
                "raw_timing_observation_preserved": True,
                "cross_regime_baseline_comparison_allowed": False,
                "same_regime_analysis_allowed": regime_context_known,
                "messaging_during_travel_allowed": True,
                "negative_nonresponse_inferred_from_timing": False,
                "sleep_window_inferred": False,
                "work_training_regime_inferred": False,
                "branch_state_mutated": False,
                "branch_resolution_performed": False,
                "intent_inferred": False,
                "relational_contraction_inferred": False,
                "boundary_or_consent_gate_changed": False,
                "raw_evidence_mutated": False,
                "source_tier_upgraded": False,
            }
            c.execute(
                """
                INSERT INTO relational_travel_regime_assessments(
                    assessment_id,relation_id,subject_person_id,channel,
                    interval_start,interval_end,knowledge_cutoff,status,
                    regime_context_known,context_regime,
                    cross_regime_latency_comparison_eligible,
                    negative_nonresponse_from_timing_eligible,
                    availability_censoring_performed,
                    overlap_start,overlap_end,reason,regime_ids_json,
                    regime_fingerprint,derived_source_tier,
                    metadata_json,created_at
                ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                """,
                (
                    assessment_id,
                    relation_id,
                    subject,
                    resolved_channel,
                    str(interval_start),
                    str(interval_end),
                    str(knowledge_cutoff),
                    status,
                    1 if regime_context_known else 0,
                    context_regime,
                    0,
                    0,
                    0,
                    overlap_start,
                    overlap_end,
                    reason,
                    _json(selected_ids),
                    regime_fingerprint,
                    derived_tier,
                    _json(metadata),
                    utcnow(),
                ),
            )
            self.store._audit(
                c,
                relation_id,
                "TRAVEL_REGIME_ASSESSED",
                "temporal_travel_regime_assessment",
                assessment_id,
                actor=actor,
                payload={
                    "subject_person_id": subject,
                    "status": status,
                    "context_regime": context_regime,
                    "regime_ids": selected_ids,
                    "availability_censoring_performed": False,
                    "timezone_shift_inferred": False,
                    "negative_nonresponse_inferred": False,
                },
            )
            row = c.execute(
                """
                SELECT * FROM relational_travel_regime_assessments
                WHERE assessment_id=?
                """,
                (assessment_id,),
            ).fetchone()
        item = self._travel_regime_assessment_item(row)
        item["deduplicated"] = False
        return item

    def list_travel_regime_assessments(
        self,
        relation_id: str,
        *,
        subject_person_id: str | None = None,
        limit: int = 500,
    ) -> list[dict[str, Any]]:
        self.store.get_relation(relation_id)
        where = ["relation_id=?"]
        params: list[Any] = [str(relation_id).strip()]
        if subject_person_id:
            where.append("subject_person_id=?")
            params.append(str(subject_person_id).strip())
        params.append(max(1, min(5000, int(limit))))
        with self.store.connect() as c:
            rows = c.execute(
                f"""
                SELECT * FROM relational_travel_regime_assessments
                WHERE {" AND ".join(where)}
                ORDER BY created_at,assessment_id
                LIMIT ?
                """,
                tuple(params),
            ).fetchall()
        return [
            self._travel_regime_assessment_item(row)
            for row in rows
        ]

    @staticmethod
    def _pending_branch_item(row: Any) -> dict[str, Any]:
        item = dict(row)
        item["resolution_condition"] = _decode(
            item.pop("resolution_condition_json"), {}
        )
        item["metadata"] = _decode(item.pop("metadata_json"), {})
        item["schema"] = CROSS_DAY_BRANCH_SCHEMA
        item["owner"] = "TemporalEngine/BranchManager"
        return item

    @staticmethod
    def _branch_carry_item(row: Any) -> dict[str, Any]:
        item = dict(row)
        item["metadata"] = _decode(item.pop("metadata_json"), {})
        item["schema"] = CROSS_DAY_BRANCH_SCHEMA
        item["owner"] = "TemporalEngine/BranchManager"
        return item

    def register_pending_branch(
        self,
        *,
        relation_id: str,
        source_event_id: str,
        branch_kind: str,
        pending_basis: str,
        resolution_condition: dict[str, Any],
        awaiting_person_id: str | None = None,
        channel: str | None = None,
        note: str = "",
        actor: str = "system",
    ) -> dict[str, Any]:
        relation_id = str(relation_id or "").strip()
        source_event_id = str(source_event_id or "").strip()
        branch_kind = str(branch_kind or "").strip().upper()
        pending_basis = str(pending_basis or "").strip().upper()
        allowed_kinds = {
            "MESSAGE_RETURN",
            "READ_STATE",
            "FOLLOW_THROUGH",
            "FUTURE_ROUTE",
            "EXPOSURE_RETURN",
        }
        allowed_pending = {
            "UNSEEN_PENDING",
            "EXPOSURE_PENDING",
            "REPLY_PENDING",
            "SEEN_REPLY_PENDING",
            "FOLLOW_THROUGH_PENDING",
            "FUTURE_ROUTE_PENDING",
        }
        if not relation_id or not source_event_id:
            raise ValueError(
                CROSS_DAY_BRANCH_ERROR
                + ": relation_id and source_event_id are required"
            )
        if branch_kind not in allowed_kinds:
            raise ValueError(
                CROSS_DAY_BRANCH_ERROR + ": unsupported branch_kind"
            )
        if pending_basis not in allowed_pending:
            raise ValueError(
                CROSS_DAY_BRANCH_ERROR + ": unsupported pending_basis"
            )
        if (
            not isinstance(resolution_condition, dict)
            or not resolution_condition
        ):
            raise ValueError(
                CROSS_DAY_BRANCH_ERROR
                + ": explicit resolution_condition is required"
            )

        relation = self.store.get_relation(relation_id)
        with self.store.connect() as c:
            event = c.execute(
                """
                SELECT * FROM evidence_events
                WHERE event_id=? AND relation_id=?
                """,
                (source_event_id, relation_id),
            ).fetchone()
            if event is None:
                raise KeyError(source_event_id)
            event_item = dict(event)
            originator = str(
                event_item["actor_person_id"] or ""
            ).strip()
            awaiting = str(
                awaiting_person_id
                or event_item["target_person_id"]
                or ""
            ).strip()
            relation_people = {
                str(relation.get("person_a_id") or ""),
                str(relation.get("person_b_id") or ""),
            }
            if not originator or originator not in relation_people:
                raise ValueError(
                    CROSS_DAY_BRANCH_ERROR
                    + ": source event originator is outside the relation"
                )
            if not awaiting or awaiting not in relation_people:
                raise ValueError(
                    CROSS_DAY_BRANCH_ERROR
                    + ": awaiting person is outside the relation"
                )
            if awaiting == originator:
                raise ValueError(
                    CROSS_DAY_BRANCH_ERROR
                    + ": branch cannot await the source originator"
                )
            event_target = str(
                event_item["target_person_id"] or ""
            ).strip()
            if event_target and event_target != awaiting:
                raise ValueError(
                    CROSS_DAY_BRANCH_ERROR
                    + ": awaiting person conflicts with source target"
                )

            resolved_channel = (
                str(channel).strip()
                if channel is not None
                else str(event_item["channel"] or "").strip()
            )
            if (
                str(event_item["channel"] or "").strip()
                and resolved_channel
                != str(event_item["channel"] or "").strip()
            ):
                raise ValueError(
                    CROSS_DAY_BRANCH_ERROR
                    + ": branch channel conflicts with source event"
                )
            opened_at = str(event_item["event_time"])
            self._temporal_instant(
                opened_at,
                "branch source EventTime",
                CROSS_DAY_BRANCH_ERROR,
            )
            opened_known = str(
                event_item["available_to_engine_at"]
            )
            self._temporal_instant(
                opened_known,
                "branch source AvailableToEngineAt",
                CROSS_DAY_BRANCH_ERROR,
            )
            opened_local_date = opened_at[:10]
            source_tier = str(
                event_item["source_tier"] or "unknown"
            ).strip().lower()

            fingerprint_payload = {
                "relation_id": relation_id,
                "source_event_id": source_event_id,
                "branch_kind": branch_kind,
                "originator_person_id": originator,
                "awaiting_person_id": awaiting,
                "channel": resolved_channel,
                "pending_basis": pending_basis,
                "resolution_condition": resolution_condition,
            }
            branch_fingerprint = hashlib.sha256(
                _json(fingerprint_payload).encode("utf-8")
            ).hexdigest()
            existing = c.execute(
                """
                SELECT * FROM relational_pending_branches
                WHERE branch_fingerprint=?
                """,
                (branch_fingerprint,),
            ).fetchone()
            if existing is not None:
                item = self._pending_branch_item(existing)
                item["deduplicated"] = True
                return item

            branch_id = "rel-pending-branch-" + uuid.uuid4().hex
            metadata = {
                "source_schema": "C04; LT-GE-EOD-CLOSE-1.2",
                "source_capability": "CAP-079",
                "source_kind": str(event_item["source_kind"]),
                "source_ref": str(event_item["source_ref"]),
                "source_revision_id": str(
                    event_item["source_revision_id"]
                ),
                "evidence_unit_id": str(
                    event_item["evidence_unit_id"]
                ),
                "event_origin": str(event_item["event_origin"]),
                "runtime_eligible": bool(
                    event_item["runtime_eligible"]
                ),
                "ingest_sequence": int(
                    event_item["ingest_sequence"]
                ),
                "unread_is_rejection": False,
                "pending_is_negative_evidence": False,
                "negative_nonresponse_inferred": False,
                "branch_resolution_performed": False,
                "resolution_owner": "transaction 76",
                "formal_eod_rewritten": False,
                "raw_evidence_mutated": False,
                "source_tier_upgraded": False,
            }
            c.execute(
                """
                INSERT INTO relational_pending_branches(
                    branch_id,relation_id,source_event_id,branch_kind,
                    originator_person_id,awaiting_person_id,channel,
                    opened_at,opened_available_to_engine_at,
                    opened_local_date,status,pending_basis,
                    resolution_condition_json,source_tier,
                    branch_fingerprint,note,metadata_json,created_at
                ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                """,
                (
                    branch_id,
                    relation_id,
                    source_event_id,
                    branch_kind,
                    originator,
                    awaiting,
                    resolved_channel,
                    opened_at,
                    opened_known,
                    opened_local_date,
                    "OPEN",
                    pending_basis,
                    _json(resolution_condition),
                    source_tier,
                    branch_fingerprint,
                    str(note or "").strip()[:8000],
                    _json(metadata),
                    utcnow(),
                ),
            )
            self.store._audit(
                c,
                relation_id,
                "PENDING_BRANCH_REGISTERED",
                "temporal_pending_branch",
                branch_id,
                actor=actor,
                payload={
                    "source_event_id": source_event_id,
                    "branch_kind": branch_kind,
                    "pending_basis": pending_basis,
                    "status": "OPEN",
                    "branch_resolution_performed": False,
                    "pending_is_negative_evidence": False,
                },
            )
            row = c.execute(
                """
                SELECT * FROM relational_pending_branches
                WHERE branch_id=?
                """,
                (branch_id,),
            ).fetchone()
        item = self._pending_branch_item(row)
        item["deduplicated"] = False
        return item

    def list_pending_branches(
        self,
        relation_id: str,
        *,
        status: str | None = None,
        awaiting_person_id: str | None = None,
        limit: int = 500,
    ) -> list[dict[str, Any]]:
        self.store.get_relation(relation_id)
        where = ["b.relation_id=?"]
        params: list[Any] = [str(relation_id).strip()]
        if status:
            where.append("b.status=?")
            params.append(str(status).strip().upper())
        if awaiting_person_id:
            where.append("b.awaiting_person_id=?")
            params.append(str(awaiting_person_id).strip())
        params.append(max(1, min(5000, int(limit))))
        with self.store.connect() as c:
            rows = c.execute(
                f"""
                SELECT b.*,
                       e.ingest_sequence AS source_ingest_sequence,
                       e.runtime_eligible AS source_runtime_eligible,
                       e.source_kind AS source_kind,
                       e.source_ref AS source_ref,
                       e.source_revision_id AS source_revision_id,
                       e.evidence_unit_id AS evidence_unit_id,
                       e.event_origin AS event_origin
                FROM relational_pending_branches b
                JOIN evidence_events e
                  ON e.event_id=b.source_event_id
                WHERE {" AND ".join(where)}
                ORDER BY b.opened_at,b.created_at
                LIMIT ?
                """,
                tuple(params),
            ).fetchall()
        items: list[dict[str, Any]] = []
        for row in rows:
            item = self._pending_branch_item(row)
            item["source_runtime_eligible"] = bool(
                item["source_runtime_eligible"]
            )
            items.append(item)
        return items

    def cross_day_branch_snapshot_for_close(
        self,
        *,
        relation_id: str,
        close_date: str,
        knowledge_cutoff: str,
        source_horizon_sequence: int,
    ) -> dict[str, Any]:
        close_date = str(close_date or "").strip()
        if not close_date:
            raise ValueError(
                CROSS_DAY_BRANCH_ERROR + ": close_date is required"
            )
        cutoff_utc = self._temporal_instant(
            knowledge_cutoff,
            "formal close knowledge cutoff",
            CROSS_DAY_BRANCH_ERROR,
        )
        horizon = int(source_horizon_sequence)
        if horizon < 0:
            raise ValueError(
                CROSS_DAY_BRANCH_ERROR
                + ": source_horizon_sequence must be nonnegative"
            )
        branches = self.list_pending_branches(
            relation_id,
            status="OPEN",
            limit=5000,
        )
        carried: list[dict[str, Any]] = []
        excluded: list[dict[str, Any]] = []
        for item in branches:
            known_utc = self._temporal_instant(
                str(item["opened_available_to_engine_at"]),
                "branch AvailableToEngineAt",
                CROSS_DAY_BRANCH_ERROR,
            )
            reasons: list[str] = []
            if not bool(item["source_runtime_eligible"]):
                reasons.append("source_not_runtime_eligible")
            if int(item["source_ingest_sequence"]) > horizon:
                reasons.append("source_beyond_close_horizon")
            if known_utc > cutoff_utc:
                reasons.append("branch_not_known_at_close")
            if str(item["opened_local_date"]) > close_date:
                reasons.append("branch_opens_after_close_date")
            if reasons:
                excluded.append(
                    {
                        "branch_id": item["branch_id"],
                        "reasons": reasons,
                    }
                )
                continue
            carried.append(
                {
                    "branch_id": item["branch_id"],
                    "status": "OPEN",
                    "source_event_id": item["source_event_id"],
                    "branch_kind": item["branch_kind"],
                    "originator_person_id":
                        item["originator_person_id"],
                    "awaiting_person_id":
                        item["awaiting_person_id"],
                    "channel": item["channel"],
                    "opened_at": item["opened_at"],
                    "opened_available_to_engine_at":
                        item["opened_available_to_engine_at"],
                    "opened_local_date":
                        item["opened_local_date"],
                    "pending_basis": item["pending_basis"],
                    "resolution_condition":
                        item["resolution_condition"],
                    "source_tier": item["source_tier"],
                    "source_ref": item["source_ref"],
                    "source_revision_id":
                        item["source_revision_id"],
                    "evidence_unit_id": item["evidence_unit_id"],
                    "event_origin": item["event_origin"],
                    "source_ingest_sequence":
                        int(item["source_ingest_sequence"]),
                    "branch_fingerprint":
                        item["branch_fingerprint"],
                    "governed_branch_store": True,
                    "pending_is_negative_evidence": False,
                    "branch_resolution_performed": False,
                }
            )
        return {
            "schema": CROSS_DAY_BRANCH_SCHEMA,
            "owner": "TemporalEngine/BranchManager",
            "relation_id": relation_id,
            "close_date": close_date,
            "knowledge_cutoff": str(knowledge_cutoff),
            "source_horizon_sequence": horizon,
            "status": "PASS",
            "branches": carried,
            "excluded": excluded,
            "branch_count": len(carried),
            "formal_eod_rewritten": False,
            "negative_nonresponse_inferred": False,
            "branch_resolution_performed": False,
        }

    def persist_cross_day_branch_carries(
        self,
        *,
        relation_id: str,
        branch_snapshot: dict[str, Any],
        close_date: str,
        close_id: str,
        carried_to_date: str,
        checkpoint_id: str,
        actor: str = "system",
    ) -> dict[str, Any]:
        if (
            not isinstance(branch_snapshot, dict)
            or branch_snapshot.get("schema")
            != CROSS_DAY_BRANCH_SCHEMA
        ):
            raise ValueError(
                CROSS_DAY_BRANCH_ERROR
                + ": governed branch snapshot is required"
            )
        branches = branch_snapshot.get("branches")
        if not isinstance(branches, list):
            raise ValueError(
                CROSS_DAY_BRANCH_ERROR
                + ": branch snapshot branches must be a list"
            )
        created: list[dict[str, Any]] = []
        with self.store.connect() as c:
            for branch in branches:
                branch_id = str(
                    (branch or {}).get("branch_id") or ""
                ).strip()
                if not branch_id:
                    raise ValueError(
                        CROSS_DAY_BRANCH_ERROR
                        + ": branch snapshot is missing branch_id"
                    )
                durable = c.execute(
                    """
                    SELECT * FROM relational_pending_branches
                    WHERE branch_id=? AND relation_id=?
                    """,
                    (branch_id, relation_id),
                ).fetchone()
                if durable is None:
                    raise RuntimeError(
                        CROSS_DAY_BRANCH_ERROR
                        + ": branch snapshot does not resolve durably"
                    )
                if str(durable["status"]) != "OPEN":
                    raise RuntimeError(
                        CROSS_DAY_BRANCH_ERROR
                        + ": only OPEN branches may be carried"
                    )
                carry_payload = {
                    "relation_id": relation_id,
                    "branch_id": branch_id,
                    "close_date": str(close_date),
                    "close_id": str(close_id),
                    "source_horizon_sequence": int(
                        branch_snapshot.get(
                            "source_horizon_sequence"
                        ) or 0
                    ),
                    "knowledge_cutoff": str(
                        branch_snapshot.get("knowledge_cutoff") or ""
                    ),
                    "carried_to_date": str(carried_to_date),
                    "checkpoint_id": str(checkpoint_id),
                    "branch_fingerprint":
                        str(durable["branch_fingerprint"]),
                }
                carry_fingerprint = hashlib.sha256(
                    _json(carry_payload).encode("utf-8")
                ).hexdigest()
                existing = c.execute(
                    """
                    SELECT * FROM relational_cross_day_branch_carries
                    WHERE carry_fingerprint=?
                    """,
                    (carry_fingerprint,),
                ).fetchone()
                if existing is not None:
                    item = self._branch_carry_item(existing)
                    item["deduplicated"] = True
                    created.append(item)
                    continue
                carry_id = "rel-branch-carry-" + uuid.uuid4().hex
                metadata = {
                    "source_schema": "LT-GE-EOD-CLOSE-1.2",
                    "source_capability": "CAP-079",
                    "formal_close_preserves_open_branch": True,
                    "next_day_checkpoint_contains_branch": True,
                    "prior_day_state_reopened": False,
                    "late_prior_day_noncontact_invented": False,
                    "pending_is_negative_evidence": False,
                    "negative_nonresponse_inferred": False,
                    "branch_resolution_performed": False,
                    "resolution_owner": "transaction 76",
                    "branch_status_mutated": False,
                    "raw_evidence_mutated": False,
                }
                c.execute(
                    """
                    INSERT INTO relational_cross_day_branch_carries(
                        carry_id,relation_id,branch_id,close_date,close_id,
                        source_horizon_sequence,knowledge_cutoff,
                        carried_to_date,checkpoint_id,status,
                        branch_fingerprint,carry_fingerprint,
                        metadata_json,created_at
                    ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                    """,
                    (
                        carry_id,
                        relation_id,
                        branch_id,
                        str(close_date),
                        str(close_id),
                        int(
                            branch_snapshot.get(
                                "source_horizon_sequence"
                            ) or 0
                        ),
                        str(
                            branch_snapshot.get(
                                "knowledge_cutoff"
                            ) or ""
                        ),
                        str(carried_to_date),
                        str(checkpoint_id),
                        "CARRIED_OPEN",
                        str(durable["branch_fingerprint"]),
                        carry_fingerprint,
                        _json(metadata),
                        utcnow(),
                    ),
                )
                self.store._audit(
                    c,
                    relation_id,
                    "CROSS_DAY_BRANCH_CARRIED",
                    "temporal_cross_day_branch_carry",
                    carry_id,
                    actor=actor,
                    payload={
                        "branch_id": branch_id,
                        "close_date": close_date,
                        "carried_to_date": carried_to_date,
                        "checkpoint_id": checkpoint_id,
                        "status": "CARRIED_OPEN",
                        "branch_resolution_performed": False,
                    },
                )
                row = c.execute(
                    """
                    SELECT * FROM relational_cross_day_branch_carries
                    WHERE carry_id=?
                    """,
                    (carry_id,),
                ).fetchone()
                item = self._branch_carry_item(row)
                item["deduplicated"] = False
                created.append(item)

        readback = self.list_cross_day_branch_carries(
            relation_id,
            close_id=close_id,
            limit=5000,
        )
        expected_ids = {
            str(item.get("branch_id"))
            for item in branches
        }
        actual_ids = {
            str(item.get("branch_id"))
            for item in readback
        }
        verified = expected_ids == actual_ids
        if not verified:
            raise RuntimeError(
                CROSS_DAY_BRANCH_ERROR
                + ": carry durable readback mismatch"
            )
        return {
            "schema": CROSS_DAY_BRANCH_SCHEMA,
            "owner": "TemporalEngine/BranchManager",
            "relation_id": relation_id,
            "close_date": str(close_date),
            "close_id": str(close_id),
            "carried_to_date": str(carried_to_date),
            "checkpoint_id": str(checkpoint_id),
            "status": "PASS",
            "carry_count": len(readback),
            "branch_ids": sorted(actual_ids),
            "carries": readback,
            "verified": True,
            "branch_resolution_performed": False,
            "formal_eod_rewritten": False,
        }

    def list_cross_day_branch_carries(
        self,
        relation_id: str,
        *,
        close_id: str | None = None,
        branch_id: str | None = None,
        limit: int = 500,
    ) -> list[dict[str, Any]]:
        self.store.get_relation(relation_id)
        where = ["relation_id=?"]
        params: list[Any] = [str(relation_id).strip()]
        if close_id:
            where.append("close_id=?")
            params.append(str(close_id).strip())
        if branch_id:
            where.append("branch_id=?")
            params.append(str(branch_id).strip())
        params.append(max(1, min(5000, int(limit))))
        with self.store.connect() as c:
            rows = c.execute(
                f"""
                SELECT * FROM relational_cross_day_branch_carries
                WHERE {" AND ".join(where)}
                ORDER BY close_date,created_at
                LIMIT ?
                """,
                tuple(params),
            ).fetchall()
        return [self._branch_carry_item(row) for row in rows]

    @staticmethod
    def _branch_resolution_item(row: Any) -> dict[str, Any]:
        item = dict(row)
        item["metadata"] = _decode(item.pop("metadata_json"), {})
        item["schema"] = CROSS_DAY_BRANCH_SCHEMA
        item["owner"] = "TemporalEngine/BranchManager"
        return item

    @staticmethod
    def _branch_resolution_token(resolution_kind: str) -> str:
        mapping = {
            "VERIFIED_SEEN": "verified_seen_event",
            "DIRECT_REPLY": "direct_reply_event",
            "FOLLOW_THROUGH": "follow_through_event",
            "FUTURE_ROUTE_OCCURRED": "future_route_event",
            "EXPOSURE_CONFIRMED": "exposure_event",
        }
        return mapping.get(str(resolution_kind or "").strip().upper(), "")

    @classmethod
    def _branch_condition_allows_resolution(
        cls,
        condition: dict[str, Any],
        resolution_kind: str,
    ) -> bool:
        token = cls._branch_resolution_token(resolution_kind)
        if not token or not isinstance(condition, dict):
            return False
        if condition.get(token) is True:
            return True
        any_of = condition.get("any_of")
        if isinstance(any_of, list):
            return token in {
                str(value or "").strip()
                for value in any_of
            }
        return False

    def resolve_pending_branch(
        self,
        *,
        relation_id: str,
        branch_id: str,
        resolution_event_id: str,
        resolution_kind: str,
        note: str = "",
        actor: str = "system",
    ) -> dict[str, Any]:
        relation_id = str(relation_id or "").strip()
        branch_id = str(branch_id or "").strip()
        resolution_event_id = str(resolution_event_id or "").strip()
        resolution_kind = str(resolution_kind or "").strip().upper()
        allowed_kinds = {
            "VERIFIED_SEEN",
            "DIRECT_REPLY",
            "FOLLOW_THROUGH",
            "FUTURE_ROUTE_OCCURRED",
            "EXPOSURE_CONFIRMED",
        }
        if not relation_id or not branch_id or not resolution_event_id:
            raise ValueError(
                CROSS_DAY_BRANCH_ERROR
                + ": relation_id, branch_id, and resolution_event_id are required"
            )
        if resolution_kind not in allowed_kinds:
            raise ValueError(
                CROSS_DAY_BRANCH_ERROR + ": unsupported resolution_kind"
            )

        self.store.get_relation(relation_id)
        with self.store.connect() as c:
            branch = c.execute(
                """
                SELECT * FROM relational_pending_branches
                WHERE branch_id=? AND relation_id=?
                """,
                (branch_id, relation_id),
            ).fetchone()
            if branch is None:
                raise KeyError(branch_id)
            branch_item = dict(branch)

            prior_resolution = c.execute(
                """
                SELECT * FROM relational_branch_resolutions
                WHERE branch_id=? AND relation_id=?
                """,
                (branch_id, relation_id),
            ).fetchone()
            if prior_resolution is not None:
                item = self._branch_resolution_item(prior_resolution)
                if (
                    str(item["resolution_event_id"]) != resolution_event_id
                    or str(item["resolution_kind"]) != resolution_kind
                ):
                    raise ValueError(
                        CROSS_DAY_BRANCH_ERROR
                        + ": branch is already resolved by different evidence"
                    )
                item["deduplicated"] = True
                return item

            if str(branch_item["status"]) != "OPEN":
                raise ValueError(
                    CROSS_DAY_BRANCH_ERROR
                    + ": only OPEN branches may be resolved"
                )

            event = c.execute(
                """
                SELECT * FROM evidence_events
                WHERE event_id=? AND relation_id=?
                """,
                (resolution_event_id, relation_id),
            ).fetchone()
            if event is None:
                raise KeyError(resolution_event_id)
            event_item = dict(event)
            if not bool(event_item["runtime_eligible"]):
                return {
                    "schema": CROSS_DAY_BRANCH_SCHEMA,
                    "owner": "TemporalEngine/BranchManager",
                    "relation_id": relation_id,
                    "branch_id": branch_id,
                    "resolution_event_id": resolution_event_id,
                    "resolution_kind": resolution_kind,
                    "status": "NO_MATCH",
                    "reason": "resolution_event_not_runtime_eligible",
                    "branch_mutated": False,
                    "formal_eod_rewritten": False,
                    "deduplicated": False,
                }

            condition = _decode(
                branch_item["resolution_condition_json"],
                {},
            )
            if not self._branch_condition_allows_resolution(
                condition,
                resolution_kind,
            ):
                return {
                    "schema": CROSS_DAY_BRANCH_SCHEMA,
                    "owner": "TemporalEngine/BranchManager",
                    "relation_id": relation_id,
                    "branch_id": branch_id,
                    "resolution_event_id": resolution_event_id,
                    "resolution_kind": resolution_kind,
                    "status": "NO_MATCH",
                    "reason": "resolution_kind_not_allowed_by_branch_condition",
                    "branch_mutated": False,
                    "formal_eod_rewritten": False,
                    "deduplicated": False,
                }

            opened_utc = self._temporal_instant(
                str(branch_item["opened_at"]),
                "branch opened EventTime",
                CROSS_DAY_BRANCH_ERROR,
            )
            resolved_at = str(event_item["event_time"])
            resolved_utc = self._temporal_instant(
                resolved_at,
                "resolution EventTime",
                CROSS_DAY_BRANCH_ERROR,
            )
            if resolved_utc < opened_utc:
                return {
                    "schema": CROSS_DAY_BRANCH_SCHEMA,
                    "owner": "TemporalEngine/BranchManager",
                    "relation_id": relation_id,
                    "branch_id": branch_id,
                    "resolution_event_id": resolution_event_id,
                    "resolution_kind": resolution_kind,
                    "status": "NO_MATCH",
                    "reason": "resolution_event_precedes_branch",
                    "branch_mutated": False,
                    "formal_eod_rewritten": False,
                    "deduplicated": False,
                }

            event_actor = str(
                event_item["actor_person_id"] or ""
            ).strip()
            if event_actor != str(branch_item["awaiting_person_id"]):
                return {
                    "schema": CROSS_DAY_BRANCH_SCHEMA,
                    "owner": "TemporalEngine/BranchManager",
                    "relation_id": relation_id,
                    "branch_id": branch_id,
                    "resolution_event_id": resolution_event_id,
                    "resolution_kind": resolution_kind,
                    "status": "NO_MATCH",
                    "reason": "resolution_actor_is_not_awaited_person",
                    "branch_mutated": False,
                    "formal_eod_rewritten": False,
                    "deduplicated": False,
                }

            event_target = str(
                event_item["target_person_id"] or ""
            ).strip()
            target_must_match_originator = resolution_kind in {
                "VERIFIED_SEEN",
                "DIRECT_REPLY",
                "EXPOSURE_CONFIRMED",
            }
            if (
                target_must_match_originator
                and event_target
                and event_target
                != str(branch_item["originator_person_id"])
            ):
                return {
                    "schema": CROSS_DAY_BRANCH_SCHEMA,
                    "owner": "TemporalEngine/BranchManager",
                    "relation_id": relation_id,
                    "branch_id": branch_id,
                    "resolution_event_id": resolution_event_id,
                    "resolution_kind": resolution_kind,
                    "status": "NO_MATCH",
                    "reason": "resolution_target_conflicts_with_branch_originator",
                    "branch_mutated": False,
                    "formal_eod_rewritten": False,
                    "deduplicated": False,
                }

            metadata = _decode(
                event_item["metadata_json"],
                {},
            )
            causal_parent_ids = _decode(
                event_item["causal_parent_ids_json"],
                [],
            )
            source_event_id = str(branch_item["source_event_id"])
            explicit_links = {
                str(metadata.get("reply_to_event_id") or "").strip(),
                str(metadata.get("seen_event_id") or "").strip(),
                str(metadata.get("observed_event_id") or "").strip(),
                str(metadata.get("related_event_id") or "").strip(),
            }
            linked_by_source = (
                source_event_id in {
                    str(value or "").strip()
                    for value in causal_parent_ids
                }
                or source_event_id in explicit_links
            )
            linked_by_branch = (
                str(metadata.get("branch_id") or "").strip()
                == branch_id
            )
            allow_unlinked = (
                condition.get("allow_unlinked_matching_event")
                is True
            )
            if not (linked_by_source or linked_by_branch or allow_unlinked):
                return {
                    "schema": CROSS_DAY_BRANCH_SCHEMA,
                    "owner": "TemporalEngine/BranchManager",
                    "relation_id": relation_id,
                    "branch_id": branch_id,
                    "resolution_event_id": resolution_event_id,
                    "resolution_kind": resolution_kind,
                    "status": "NO_MATCH",
                    "reason": "resolution_event_not_explicitly_linked_to_branch",
                    "branch_mutated": False,
                    "formal_eod_rewritten": False,
                    "deduplicated": False,
                }

            branch_channel = str(
                branch_item["channel"] or ""
            ).strip()
            event_channel = str(
                event_item["channel"] or ""
            ).strip()
            allow_cross_channel = (
                condition.get("allow_cross_channel") is True
            )
            if (
                branch_channel
                and event_channel
                and branch_channel != event_channel
                and not allow_cross_channel
            ):
                return {
                    "schema": CROSS_DAY_BRANCH_SCHEMA,
                    "owner": "TemporalEngine/BranchManager",
                    "relation_id": relation_id,
                    "branch_id": branch_id,
                    "resolution_event_id": resolution_event_id,
                    "resolution_kind": resolution_kind,
                    "status": "NO_MATCH",
                    "reason": "resolution_channel_mismatch",
                    "branch_mutated": False,
                    "formal_eod_rewritten": False,
                    "deduplicated": False,
                }

            resolved_known = str(
                event_item["available_to_engine_at"]
            )
            self._temporal_instant(
                resolved_known,
                "resolution AvailableToEngineAt",
                CROSS_DAY_BRANCH_ERROR,
            )
            branch_tier = str(
                branch_item["source_tier"] or "unknown"
            ).strip().lower()
            resolution_tier = str(
                event_item["source_tier"] or "unknown"
            ).strip().lower()
            derived_tier = self._conservative_source_tier(
                branch_tier,
                resolution_tier,
            )

            exact_seen_at: str | None = None
            seen_by: str | None = None
            exposure_confirmed = resolution_kind in {
                "VERIFIED_SEEN",
                "DIRECT_REPLY",
                "EXPOSURE_CONFIRMED",
            }
            if resolution_kind == "VERIFIED_SEEN":
                exact_seen_at = resolved_at
                seen_by = resolved_at
            elif resolution_kind in {
                "DIRECT_REPLY",
                "EXPOSURE_CONFIRMED",
            }:
                seen_by = resolved_at

            resolution_payload = {
                "relation_id": relation_id,
                "branch_id": branch_id,
                "source_event_id": source_event_id,
                "resolution_event_id": resolution_event_id,
                "resolution_kind": resolution_kind,
                "resolved_at": resolved_at,
                "resolved_available_to_engine_at": resolved_known,
                "branch_fingerprint":
                    str(branch_item["branch_fingerprint"]),
            }
            resolution_fingerprint = hashlib.sha256(
                _json(resolution_payload).encode("utf-8")
            ).hexdigest()
            resolution_id = (
                "rel-branch-resolution-" + uuid.uuid4().hex
            )

            prior_carries = c.execute(
                """
                SELECT carry_id,close_date,close_id,carried_to_date,
                       checkpoint_id,status,carry_fingerprint
                FROM relational_cross_day_branch_carries
                WHERE relation_id=? AND branch_id=?
                ORDER BY close_date,created_at
                """,
                (relation_id, branch_id),
            ).fetchall()
            prior_carry_snapshot = [
                dict(row) for row in prior_carries
            ]
            prior_eod_close_ids = sorted(
                {
                    str(row["close_id"])
                    for row in prior_carries
                }
            )

            resolution_metadata = {
                "source_schema": "C04",
                "source_capability": "CAP-080",
                "branch_kind": str(branch_item["branch_kind"]),
                "pending_basis": str(branch_item["pending_basis"]),
                "resolution_condition": condition,
                "linked_by_source_event": linked_by_source,
                "linked_by_branch_id": linked_by_branch,
                "unlinked_matching_explicitly_allowed":
                    allow_unlinked,
                "cross_channel_explicitly_allowed":
                    allow_cross_channel,
                "source_event_time_preserved": True,
                "resolution_event_time_preserved": True,
                "resolution_available_to_engine_at_preserved": True,
                "exposure_confirmed": exposure_confirmed,
                "seen_by": seen_by,
                "exact_seen_at": exact_seen_at,
                "exact_seen_at_inferred": False,
                "reply_implies_exact_prior_seen_at": False,
                "prior_formal_eod_rewritten": False,
                "prior_formal_close_ids": prior_eod_close_ids,
                "prior_carry_history_preserved": True,
                "prior_day_noncontact_invented": False,
                "negative_nonresponse_inferred": False,
                "intent_inferred": False,
                "relational_contraction_inferred": False,
                "boundary_or_consent_gate_changed": False,
                "raw_evidence_mutated": False,
                "source_tier_upgraded": False,
            }
            c.execute(
                """
                INSERT INTO relational_branch_resolutions(
                    resolution_id,relation_id,branch_id,source_event_id,
                    resolution_event_id,resolution_kind,resolved_at,
                    resolved_available_to_engine_at,resolution_local_date,
                    prior_status,final_status,branch_source_tier,
                    resolution_source_tier,derived_source_tier,
                    resolution_fingerprint,note,metadata_json,created_at
                ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                """,
                (
                    resolution_id,
                    relation_id,
                    branch_id,
                    source_event_id,
                    resolution_event_id,
                    resolution_kind,
                    resolved_at,
                    resolved_known,
                    resolved_at[:10],
                    "OPEN",
                    "RESOLVED",
                    branch_tier,
                    resolution_tier,
                    derived_tier,
                    resolution_fingerprint,
                    str(note or "").strip()[:8000],
                    _json(resolution_metadata),
                    utcnow(),
                ),
            )

            branch_metadata = _decode(
                branch_item["metadata_json"],
                {},
            )
            branch_metadata.update(
                {
                    "branch_resolution_performed": True,
                    "resolution_id": resolution_id,
                    "resolution_event_id": resolution_event_id,
                    "resolution_kind": resolution_kind,
                    "resolved_at": resolved_at,
                    "resolved_available_to_engine_at":
                        resolved_known,
                    "resolution_source_tier": resolution_tier,
                    "derived_resolution_source_tier":
                        derived_tier,
                    "formal_eod_rewritten": False,
                    "prior_carry_history_preserved": True,
                    "negative_nonresponse_inferred": False,
                }
            )
            transition = c.execute(
                """
                UPDATE relational_pending_branches
                SET status='RESOLVED',metadata_json=?
                WHERE branch_id=? AND relation_id=? AND status='OPEN'
                """,
                (
                    _json(branch_metadata),
                    branch_id,
                    relation_id,
                ),
            )
            if transition.rowcount != 1:
                raise RuntimeError(
                    CROSS_DAY_BRANCH_ERROR
                    + ": branch resolution state transition failed"
                )

            post_carries = c.execute(
                """
                SELECT carry_id,close_date,close_id,carried_to_date,
                       checkpoint_id,status,carry_fingerprint
                FROM relational_cross_day_branch_carries
                WHERE relation_id=? AND branch_id=?
                ORDER BY close_date,created_at
                """,
                (relation_id, branch_id),
            ).fetchall()
            if [dict(row) for row in post_carries] != prior_carry_snapshot:
                raise RuntimeError(
                    CROSS_DAY_BRANCH_ERROR
                    + ": branch resolution mutated prior carry history"
                )

            self.store._audit(
                c,
                relation_id,
                "PENDING_BRANCH_RESOLVED",
                "temporal_branch_resolution",
                resolution_id,
                actor=actor,
                payload={
                    "branch_id": branch_id,
                    "source_event_id": source_event_id,
                    "resolution_event_id": resolution_event_id,
                    "resolution_kind": resolution_kind,
                    "resolved_at": resolved_at,
                    "prior_formal_eod_rewritten": False,
                    "exact_seen_at_inferred": False,
                },
            )
            row = c.execute(
                """
                SELECT * FROM relational_branch_resolutions
                WHERE resolution_id=?
                """,
                (resolution_id,),
            ).fetchone()

        item = self._branch_resolution_item(row)
        item["deduplicated"] = False
        return item

    def list_branch_resolutions(
        self,
        relation_id: str,
        *,
        branch_id: str | None = None,
        resolution_kind: str | None = None,
        limit: int = 500,
    ) -> list[dict[str, Any]]:
        self.store.get_relation(relation_id)
        where = ["relation_id=?"]
        params: list[Any] = [str(relation_id).strip()]
        if branch_id:
            where.append("branch_id=?")
            params.append(str(branch_id).strip())
        if resolution_kind:
            where.append("resolution_kind=?")
            params.append(str(resolution_kind).strip().upper())
        params.append(max(1, min(5000, int(limit))))
        with self.store.connect() as c:
            rows = c.execute(
                f"""
                SELECT * FROM relational_branch_resolutions
                WHERE {" AND ".join(where)}
                ORDER BY resolved_at,created_at
                LIMIT ?
                """,
                tuple(params),
            ).fetchall()
        return [
            self._branch_resolution_item(row)
            for row in rows
        ]

    def record_temporal_sample(
        self,
        *,
        relation_id: str,
        event_id: str | None,
        channel: str | None,
        context_regime: str,
        sample_kind: str,
        sample_seconds: float | None,
        eligible: bool,
        exclusion_reason: str = "",
        observed_at: str,
    ) -> dict[str, Any]:
        context_regime = str(context_regime or "unknown")
        sample_kind = str(sample_kind or "unknown")
        observed_at = str(observed_at or "").strip()
        if not observed_at:
            raise ValueError("temporal sample observed_at is required")
        sample_value = (
            None if sample_seconds is None else float(sample_seconds)
        )
        eligible_value = int(bool(eligible))
        exclusion = exclusion_reason or None
        with self.store.connect() as c:
            existing = c.execute(
                """
                SELECT * FROM relational_temporal_samples
                WHERE relation_id=?
                  AND COALESCE(event_id,'')=?
                  AND COALESCE(channel,'')=?
                  AND context_regime=?
                  AND sample_kind=?
                  AND (
                    (sample_seconds IS NULL AND ? IS NULL)
                    OR sample_seconds=?
                  )
                  AND eligible=?
                  AND COALESCE(exclusion_reason,'')=?
                  AND observed_at=?
                ORDER BY created_at LIMIT 1
                """,
                (
                    relation_id,
                    str(event_id or ""),
                    str(channel or ""),
                    context_regime,
                    sample_kind,
                    sample_value,
                    sample_value,
                    eligible_value,
                    str(exclusion or ""),
                    observed_at,
                ),
            ).fetchone()
            if existing is not None:
                item = dict(existing)
                item["eligible"] = bool(item["eligible"])
                item["deduplicated"] = True
                return item
            sample_id = "rel-temporal-" + uuid.uuid4().hex
            c.execute(
                """
                INSERT INTO relational_temporal_samples VALUES(?,?,?,?,?,?,?,?,?,?,?)
                """,
                (
                    sample_id,
                    relation_id,
                    event_id,
                    channel,
                    context_regime,
                    sample_kind,
                    sample_value,
                    eligible_value,
                    exclusion,
                    observed_at,
                    utcnow(),
                ),
            )
            row = c.execute(
                "SELECT * FROM relational_temporal_samples WHERE sample_id=?",
                (sample_id,),
            ).fetchone()
        item = dict(row)
        item["eligible"] = bool(item["eligible"])
        item["deduplicated"] = False
        return item

    def temporal_model(
        self,
        relation_id: str,
        *,
        channel: str | None = None,
        context_regime: str | None = None,
        sample_kind: str = "post_view_latency",
    ) -> dict[str, Any]:
        if sample_kind == "post_view_latency":
            first_class = self.seen_reply_latency_model(
                relation_id,
                channel=channel,
                context_regime=context_regime,
            )
            if int(first_class.get("n") or 0) > 0:
                return first_class
        if sample_kind == "sent_to_reply_latency":
            return self.sent_reply_latency_model(
                relation_id,
                channel=channel,
                context_regime=context_regime,
            )
        where = ["relation_id=?", "sample_kind=?", "eligible=1"]
        params: list[Any] = [relation_id, sample_kind]
        if channel:
            where.append("channel=?")
            params.append(channel)
        if context_regime:
            where.append("context_regime=?")
            params.append(context_regime)
        with self.store.connect() as c:
            rows = c.execute(
                f"""
                SELECT sample_seconds FROM relational_temporal_samples
                WHERE {' AND '.join(where)}
                  AND sample_seconds IS NOT NULL
                ORDER BY observed_at
                """,
                tuple(params),
            ).fetchall()
        values = sorted(float(row["sample_seconds"]) for row in rows)
        n = len(values)
        if not values:
            return {
                "sample_kind": sample_kind,
                "n": 0,
                "status": "UNKNOWN",
                "window": None,
                "provisional": True,
            }
        median = values[n // 2] if n % 2 else (values[n // 2 - 1] + values[n // 2]) / 2
        low = values[max(0, int((n - 1) * 0.1))]
        high = values[min(n - 1, int((n - 1) * 0.9))]
        return {
            "sample_kind": sample_kind,
            "n": n,
            "status": "PASS" if n >= 5 else "PARTIAL",
            "median_seconds": median,
            "window": [low, high],
            "provisional": n < 5,
            "channel": channel,
            "context_regime": context_regime,
            "unseen_elapsed_is_latency": False,
            "timing_overrides_gates": False,
        }

    def verify_consistency(
        self,
        relation_id: str,
        *,
        run_id: str | None = None,
    ) -> dict[str, Any]:
        """Re-read persisted control-plane state and enforce receipt/output coherence."""
        with self.store.connect() as c:
            heads = c.execute(
                "SELECT * FROM relational_runtime_heads WHERE relation_id=?",
                (relation_id,),
            ).fetchone()
            if heads is None:
                raise KeyError(relation_id)
            target_run = run_id or str(heads["latest_run_id"] or "")
            if not target_run:
                raise RuntimeError("MSC-RC-RUNTIME-HEAD-001: latest run is missing")
            run = c.execute(
                "SELECT * FROM relational_runtime_runs WHERE run_id=? AND relation_id=?",
                (target_run, relation_id),
            ).fetchone()
            if run is None:
                raise RuntimeError("MSC-RC-RUNTIME-HEAD-001: run head does not resolve")
            next_day_checkpoint_row = c.execute(
                """
                SELECT * FROM relational_next_day_boot_checkpoints
                WHERE relation_id=? AND local_date=?
                """,
                (relation_id, str(run["local_date"])),
            ).fetchone()
            boot_receipt_row = (
                c.execute(
                    """
                    SELECT * FROM relational_runtime_receipts
                    WHERE receipt_id=? AND relation_id=? AND run_id=?
                      AND receipt_kind='BOOT'
                    """,
                    (
                        str(run["boot_receipt_id"] or ""),
                        relation_id,
                        target_run,
                    ),
                ).fetchone()
                if str(run["boot_receipt_id"] or "")
                else None
            )
            feature_rows = c.execute(
                """
                SELECT feature_key,owner,status,output_json,
                       dashboard_section
                FROM relational_feature_results
                WHERE run_id=?
                ORDER BY feature_key
                """,
                (target_run,),
            ).fetchall()
            feature_count = len(feature_rows)
            dashboard_rows = c.execute(
                """
                SELECT section_key,status,payload_json
                FROM relational_dashboard_audit
                WHERE run_id=?
                ORDER BY section_key
                """,
                (target_run,),
            ).fetchall()
            dashboard_count = len(dashboard_rows)
            prepare_row = c.execute(
                """
                SELECT * FROM relational_persistence_prepares
                WHERE run_id=? AND relation_id=?
                """,
                (target_run, relation_id),
            ).fetchone()
            validation_row = c.execute(
                """
                SELECT * FROM relational_persistence_validations
                WHERE run_id=? AND relation_id=?
                """,
                (target_run, relation_id),
            ).fetchone()
            persistence_transaction_row = c.execute(
                """
                SELECT * FROM relational_persistence_transactions
                WHERE run_id=? AND relation_id=?
                """,
                (target_run, relation_id),
            ).fetchone()
            persistence_readback_row = c.execute(
                """
                SELECT * FROM relational_persistence_readbacks
                WHERE run_id=? AND relation_id=?
                """,
                (target_run, relation_id),
            ).fetchone()
            health_reconciliation_row = c.execute(
                """
                SELECT * FROM relational_health_reconciliations
                WHERE run_id=? AND relation_id=?
                """,
                (target_run, relation_id),
            ).fetchone()
            writeback_receipt_row = (
                c.execute(
                    """
                    SELECT * FROM relational_runtime_receipts
                    WHERE receipt_id=? AND relation_id=? AND run_id=?
                      AND receipt_kind='WRITEBACK'
                    """,
                    (
                        str(run["writeback_receipt_id"] or ""),
                        relation_id,
                        target_run,
                    ),
                ).fetchone()
                if str(run["writeback_receipt_id"] or "")
                else None
            )
            receipt_coherence_row = c.execute(
                """
                SELECT * FROM relational_receipt_coherences
                WHERE run_id=? AND relation_id=?
                """,
                (target_run, relation_id),
            ).fetchone()
            idempotency_row = c.execute(
                """
                SELECT * FROM relational_persistence_idempotency
                WHERE run_id=? AND relation_id=?
                """,
                (target_run, relation_id),
            ).fetchone()
            journal_rows = c.execute(
                """
                SELECT * FROM relational_persistence_journal
                WHERE run_id=? AND relation_id=?
                ORDER BY sequence
                """,
                (target_run, relation_id),
            ).fetchall()
            previous_journal_row = (
                c.execute(
                    """
                    SELECT * FROM relational_persistence_journal
                    WHERE relation_id=? AND sequence<?
                    ORDER BY sequence DESC LIMIT 1
                    """,
                    (
                        relation_id,
                        int(journal_rows[0]["sequence"]),
                    ),
                ).fetchone()
                if journal_rows
                else None
            )
            committed_component_rows = c.execute(
                """
                SELECT * FROM relational_committed_component_state
                WHERE relation_id=?
                ORDER BY component_key
                """,
                (relation_id,),
            ).fetchall()
            stage_rows = c.execute(
                """
                SELECT phase,ordinal,stage,status,detail_json,created_at
                FROM relational_stage_results
                WHERE run_id=?
                """,
                (target_run,),
            ).fetchall()

        errors: list[str] = []
        run_metadata = _decode(run["metadata_json"], {})
        boot_manifest_meta = (
            run_metadata.get("boot_manifest")
            if isinstance(run_metadata.get("boot_manifest"), dict)
            else None
        )
        execution_plan_meta = (
            run_metadata.get("execution_plan")
            if isinstance(run_metadata.get("execution_plan"), dict)
            else None
        )
        feature_registry_meta = (
            run_metadata.get("feature_registry")
            if isinstance(run_metadata.get("feature_registry"), dict)
            else None
        )
        feature_dispatch_meta = (
            run_metadata.get("feature_dispatch")
            if isinstance(run_metadata.get("feature_dispatch"), dict)
            else None
        )
        runtime_boot_state_meta = (
            run_metadata.get("runtime_boot_state")
            if isinstance(run_metadata.get("runtime_boot_state"), dict)
            else None
        )
        boot_state_readback_meta = (
            run_metadata.get("boot_state_readback")
            if isinstance(run_metadata.get("boot_state_readback"), dict)
            else None
        )
        boot_receipt_verification_meta = (
            run_metadata.get("boot_receipt_verification")
            if isinstance(
                run_metadata.get("boot_receipt_verification"),
                dict,
            )
            else None
        )
        next_day_checkpoint_meta = (
            run_metadata.get(
                "next_day_boot_checkpoint_consumption"
            )
            if isinstance(
                run_metadata.get(
                    "next_day_boot_checkpoint_consumption"
                ),
                dict,
            )
            else None
        )
        analytics_boot_gate_meta = (
            run_metadata.get("analytics_boot_gate")
            if isinstance(
                run_metadata.get("analytics_boot_gate"),
                dict,
            )
            else None
        )
        ordered_analytic_execution_meta = (
            run_metadata.get("ordered_analytic_execution")
            if isinstance(
                run_metadata.get("ordered_analytic_execution"),
                dict,
            )
            else None
        )
        persistence_prepare_meta = (
            run_metadata.get("persistence_prepare")
            if isinstance(
                run_metadata.get("persistence_prepare"),
                dict,
            )
            else None
        )
        persistence_validation_meta = (
            run_metadata.get("persistence_validation")
            if isinstance(
                run_metadata.get("persistence_validation"),
                dict,
            )
            else None
        )
        persistence_transaction_meta = (
            run_metadata.get("persistence_transaction")
            if isinstance(
                run_metadata.get("persistence_transaction"),
                dict,
            )
            else None
        )
        persistence_readback_meta = (
            run_metadata.get("persistence_readback")
            if isinstance(
                run_metadata.get("persistence_readback"),
                dict,
            )
            else None
        )
        health_reconciliation_meta = (
            run_metadata.get("health_reconciliation")
            if isinstance(
                run_metadata.get("health_reconciliation"),
                dict,
            )
            else None
        )
        receipt_coherence_meta = (
            run_metadata.get("receipt_coherence")
            if isinstance(
                run_metadata.get("receipt_coherence"),
                dict,
            )
            else None
        )
        persistence_journal_meta = (
            run_metadata.get("persistence_journal")
            if isinstance(
                run_metadata.get("persistence_journal"),
                dict,
            )
            else None
        )
        no_data_report_meta = (
            run_metadata.get("no_data_status_emission")
            if isinstance(
                run_metadata.get("no_data_status_emission"),
                dict,
            )
            else None
        )
        rollover = (
            run_metadata.get("day_rollover")
            if isinstance(run_metadata.get("day_rollover"), dict)
            else None
        )
        daily_state_meta = (
            run_metadata.get("daily_state")
            if isinstance(run_metadata.get("daily_state"), dict)
            else None
        )
        artifact_resolution_meta = (
            run_metadata.get("artifact_resolution")
            if isinstance(run_metadata.get("artifact_resolution"), dict)
            else None
        )
        stale_head_heal_meta = (
            run_metadata.get("stale_runtime_head_self_heal")
            if isinstance(
                run_metadata.get("stale_runtime_head_self_heal"),
                dict,
            )
            else None
        )
        canonical_heads_meta = (
            run_metadata.get("canonical_heads")
            if isinstance(run_metadata.get("canonical_heads"), dict)
            else None
        )
        head_supersession_meta = (
            canonical_heads_meta.get("supersession_tracking")
            if isinstance(canonical_heads_meta, dict)
            and isinstance(
                canonical_heads_meta.get("supersession_tracking"),
                dict,
            )
            else None
        )
        event_register_meta = (
            run_metadata.get("event_register")
            if isinstance(run_metadata.get("event_register"), dict)
            else None
        )
        if boot_receipt_row is None:
            errors.append("MSC-RC-BOOT-RECEIPT-001")
            boot_receipt_payload = None
        else:
            boot_receipt_payload = _decode(
                boot_receipt_row["payload_json"],
                {},
            )
            resolved_boot_state = {
                "runtime_boot_state": boot_receipt_payload.get(
                    "runtime_boot_state"
                ),
                "boot_state_readback": boot_receipt_payload.get(
                    "boot_state_readback"
                ),
                "canonical_heads": boot_receipt_payload.get(
                    "canonical_heads"
                ),
                "daily_state_id": (
                    boot_receipt_payload.get("daily_state") or {}
                ).get("daily_state_id"),
                "event_register_id": (
                    boot_receipt_payload.get("event_register") or {}
                ).get("event_register_id"),
                "source_horizon": boot_receipt_payload.get(
                    "source_horizon"
                ),
            }
            resolved_hash = hashlib.sha256(
                _json(resolved_boot_state).encode("utf-8")
            ).hexdigest()
            receipt_readback = boot_receipt_payload.get(
                "boot_state_readback"
            )
            receipt_runtime_state = boot_receipt_payload.get(
                "runtime_boot_state"
            )
            if (
                str(boot_receipt_row["status"]) != "PASS"
                or str(boot_receipt_row["receipt_kind"]) != "BOOT"
                or boot_receipt_payload.get("schema") != BOOT_SCHEMA
                or boot_receipt_payload.get("owner") != "BootGate"
                or boot_receipt_payload.get("status") != "PASS"
                or boot_receipt_payload.get("source_contract")
                != COLD_START_SOURCE_CONTRACT
                or boot_receipt_payload.get("receipt_id")
                != str(run["boot_receipt_id"] or "")
                or boot_receipt_payload.get("run_id") != target_run
                or boot_receipt_payload.get("relation_id")
                != relation_id
                or str(boot_receipt_payload.get("local_date") or "")
                != str(run["local_date"] or "")
                or int(
                    boot_receipt_payload.get(
                        "source_horizon_sequence"
                    )
                    or 0
                )
                != int(run["source_horizon_sequence"] or 0)
                or not isinstance(receipt_runtime_state, dict)
                or receipt_runtime_state.get("schema")
                != BOOT_RUNTIME_STATE_SCHEMA
                or receipt_runtime_state.get("status") != "PASS"
                or receipt_runtime_state.get("analytics_started")
                is not False
                or not isinstance(receipt_readback, dict)
                or receipt_readback.get("schema")
                != BOOT_READBACK_SCHEMA
                or receipt_readback.get("status") != "PASS"
                or receipt_readback.get("analytics_started")
                is not False
                or receipt_readback.get("receipt_written")
                is not False
                or not all(
                    bool(value)
                    for value in (
                        receipt_readback.get("checks") or {}
                    ).values()
                )
                or boot_receipt_payload.get(
                    "resolved_boot_state_sha256"
                )
                != resolved_hash
                or int(
                    boot_receipt_payload.get(
                        "source_hard_preflight_step_count"
                    )
                    or 0
                )
                != 8
                or int(
                    boot_receipt_payload.get(
                        "native_pre_analytic_stage_count"
                    )
                    or 0
                )
                != len(PRE_ANALYTIC_STAGES)
                or int(
                    boot_receipt_payload.get(
                        "pre_receipt_stage_count"
                    )
                    or 0
                )
                != len(PRE_ANALYTIC_STAGES) - 1
                or boot_receipt_payload.get(
                    "analytics_forbidden_before_receipt"
                )
                is not True
                or boot_receipt_payload.get(
                    "analytics_started_before_receipt"
                )
                is not False
                or boot_receipt_payload.get(
                    "feature_registry_loaded_before_receipt"
                )
                is not False
                or boot_receipt_payload.get(
                    "receipt_readback_required"
                )
                is not True
                or boot_receipt_payload.get(
                    "analytics_gate_enforced_by_receipt_writer"
                )
                is not False
                or boot_receipt_payload.get(
                    "ordered_analytic_execution_performed"
                )
                is not False
                or runtime_boot_state_meta
                != receipt_runtime_state
                or boot_state_readback_meta != receipt_readback
                or boot_receipt_verification_meta is None
                or boot_receipt_verification_meta.get("schema")
                != BOOT_SCHEMA
                or boot_receipt_verification_meta.get("status")
                != "PASS"
                or boot_receipt_verification_meta.get("receipt_id")
                != str(run["boot_receipt_id"] or "")
                or boot_receipt_verification_meta.get(
                    "receipt_readback_verified"
                )
                is not True
                or boot_receipt_verification_meta.get(
                    "resolved_boot_state_sha256"
                )
                != resolved_hash
                or boot_receipt_verification_meta.get(
                    "analytics_started"
                )
                is not False
                or boot_receipt_verification_meta.get(
                    "analytics_gate_enforced"
                )
                is not False
            ):
                errors.append("MSC-RC-BOOT-RECEIPT-001")

        if boot_receipt_payload is not None:
            receipt_checkpoint = boot_receipt_payload.get(
                "next_day_boot_checkpoint_consumption"
            )
            if (
                not isinstance(receipt_checkpoint, dict)
                or next_day_checkpoint_meta != receipt_checkpoint
                or boot_receipt_verification_meta is None
                or boot_receipt_verification_meta.get(
                    "next_day_boot_checkpoint"
                )
                != receipt_checkpoint
            ):
                errors.append(NEXT_DAY_BOOT_CHECKPOINT_ERROR)
            elif next_day_checkpoint_row is None:
                if (
                    receipt_checkpoint.get("status") != "NO_OP"
                    or receipt_checkpoint.get(
                        "checkpoint_required"
                    )
                    is not False
                ):
                    errors.append(
                        NEXT_DAY_BOOT_CHECKPOINT_ERROR
                    )
            else:
                durable_checkpoint = (
                    self._next_day_checkpoint_row(
                        next_day_checkpoint_row
                    )
                )
                expected_checkpoint_hash = hashlib.sha256(
                    _json(
                        self._next_day_checkpoint_hash_core(
                            durable_checkpoint
                        )
                    ).encode("utf-8")
                ).hexdigest()
                checkpoint_checks = (
                    receipt_checkpoint.get("checks") or {}
                )
                consumed_this_run = bool(
                    receipt_checkpoint.get(
                        "checkpoint_consumed_this_run"
                    )
                )
                row_consumed_run = str(
                    next_day_checkpoint_row[
                        "consumed_run_id"
                    ]
                    or ""
                )
                row_consumed_receipt = str(
                    next_day_checkpoint_row[
                        "consumed_boot_receipt_id"
                    ]
                    or ""
                )
                if (
                    str(next_day_checkpoint_row["status"])
                    != "CONSUMED_PASS"
                    or durable_checkpoint[
                        "checkpoint_sha256"
                    ]
                    != expected_checkpoint_hash
                    or receipt_checkpoint.get("status")
                    != "PASS"
                    or receipt_checkpoint.get(
                        "checkpoint_id"
                    )
                    != durable_checkpoint["checkpoint_id"]
                    or receipt_checkpoint.get(
                        "checkpoint_sha256"
                    )
                    != durable_checkpoint[
                        "checkpoint_sha256"
                    ]
                    or (
                        checkpoint_checks
                        and not all(
                            bool(value)
                            for value in checkpoint_checks.values()
                        )
                    )
                    or receipt_checkpoint.get("failures") not in (
                        None,
                        [],
                    )
                    or receipt_checkpoint.get(
                        "late_prior_day_noncontact_invented"
                    )
                    is not False
                    or receipt_checkpoint.get(
                        "frozen_prior_day_reopened"
                    )
                    is not False
                    or (
                        consumed_this_run
                        and (
                            row_consumed_run != target_run
                            or row_consumed_receipt
                            != str(run["boot_receipt_id"] or "")
                        )
                    )
                    or (
                        not consumed_this_run
                        and receipt_checkpoint.get(
                            "checkpoint_already_consumed"
                        )
                        is not True
                    )
                ):
                    errors.append(
                        NEXT_DAY_BOOT_CHECKPOINT_ERROR
                    )


        gate_stage = next(
            (
                row
                for row in stage_rows
                if str(row["phase"]) == "boot_extension"
                and str(row["stage"])
                == "ENFORCE_ANALYTICS_BOOT_GATE"
            ),
            None,
        )
        registry_stage = next(
            (
                row
                for row in stage_rows
                if str(row["phase"]) == "boot_extension"
                and str(row["stage"]) == "LOAD_FEATURE_REGISTRY"
            ),
            None,
        )
        first_analytic_stage = min(
            (
                row
                for row in stage_rows
                if str(row["phase"]) == "analytic"
            ),
            key=lambda row: int(row["ordinal"]),
            default=None,
        )
        gate_stage_detail = (
            _decode(gate_stage["detail_json"], {})
            if gate_stage is not None
            else None
        )
        if analytics_boot_gate_meta is None or gate_stage is None:
            errors.append(ANALYTICS_BOOT_GATE_ERROR)
        else:
            gate_checks = analytics_boot_gate_meta.get("checks") or {}
            hard_gate = analytics_boot_gate_meta.get("hard_gate") or {}
            required_steps = list(
                (execution_plan_meta or {})
                .get("hard_gate", {})
                .get("required_steps")
                or []
            )
            if (
                analytics_boot_gate_meta.get("schema")
                != ANALYTICS_BOOT_GATE_SCHEMA
                or analytics_boot_gate_meta.get("owner")
                != "ExecutionGate"
                or analytics_boot_gate_meta.get("status") != "PASS"
                or analytics_boot_gate_meta.get("error_code")
                is not None
                or analytics_boot_gate_meta.get("relation_id")
                != relation_id
                or analytics_boot_gate_meta.get("run_id")
                != target_run
                or analytics_boot_gate_meta.get("boot_receipt_id")
                != str(run["boot_receipt_id"] or "")
                or analytics_boot_gate_meta.get(
                    "execution_plan_schema"
                )
                != (execution_plan_meta or {}).get("schema")
                or analytics_boot_gate_meta.get(
                    "execution_plan_source_schema"
                )
                != (execution_plan_meta or {}).get("source_schema")
                or hard_gate.get("name")
                != "PRE_ANALYTIC_BOOT_COMMIT"
                or hard_gate.get("analytics_blocked_until_pass")
                is not True
                or hard_gate.get("failure_behavior")
                != "STOP_BEFORE_ANALYTICS_AND_REPORT_FAIL"
                or hard_gate.get("required_steps") != required_steps
                or not gate_checks
                or not all(bool(value) for value in gate_checks.values())
                or analytics_boot_gate_meta.get("analytics_allowed")
                is not True
                or analytics_boot_gate_meta.get("gate_enforced")
                is not True
                or analytics_boot_gate_meta.get(
                    "evaluated_before_feature_registry_load"
                )
                is not True
                or analytics_boot_gate_meta.get(
                    "evaluated_before_analytics"
                )
                is not True
                or analytics_boot_gate_meta.get(
                    "feature_registry_loaded"
                )
                is not False
                or analytics_boot_gate_meta.get("analytics_started")
                is not False
                or analytics_boot_gate_meta.get(
                    "ordered_analytic_execution_performed"
                )
                is not False
                or str(gate_stage["status"]) != "PASS"
                or int(gate_stage["ordinal"]) != 1
                or gate_stage_detail != analytics_boot_gate_meta
                or registry_stage is None
                or int(registry_stage["ordinal"]) != 2
                or str(gate_stage["created_at"])
                > str(registry_stage["created_at"])
                or first_analytic_stage is None
                or str(gate_stage["created_at"])
                > str(first_analytic_stage["created_at"])
            ):
                errors.append(ANALYTICS_BOOT_GATE_ERROR)

        analytic_stage_rows = sorted(
            (
                row
                for row in stage_rows
                if str(row["phase"]) == "analytic"
            ),
            key=lambda row: int(row["ordinal"]),
        )
        durable_native_sequence = [
            str(row["stage"]) for row in analytic_stage_rows
        ]
        durable_stage_statuses = {
            str(row["stage"]): str(row["status"])
            for row in analytic_stage_rows
        }
        if ordered_analytic_execution_meta is None:
            errors.append(ORDERED_ANALYTIC_EXECUTION_ERROR)
        else:
            source_sequence = list(
                ordered_analytic_execution_meta.get(
                    "source_analytic_sequence"
                )
                or []
            )
            native_sequence = list(
                ordered_analytic_execution_meta.get(
                    "native_analytic_sequence"
                )
                or []
            )
            stage_pairs = list(
                ordered_analytic_execution_meta.get("stage_pairs")
                or []
            )
            completed_source = list(
                ordered_analytic_execution_meta.get(
                    "completed_source_stages"
                )
                or []
            )
            completed_native = list(
                ordered_analytic_execution_meta.get(
                    "completed_native_stages"
                )
                or []
            )
            state_statuses = (
                ordered_analytic_execution_meta.get(
                    "stage_statuses"
                )
                or {}
            )
            expected_stage_pairs = [
                {
                    "ordinal": ordinal,
                    "source_stage": source_stage,
                    "native_stage":
                        EXECUTION_PLAN_NATIVE_STAGE_ALIASES.get(
                            source_stage,
                            source_stage,
                        ),
                }
                for ordinal, source_stage in enumerate(
                    EXECUTION_PLAN_ANALYTIC_SEQUENCE,
                    start=1,
                )
            ]
            state_native_statuses = {
                str(item.get("native_stage") or ""): str(
                    item.get("status") or ""
                )
                for item in state_statuses.values()
                if isinstance(item, dict)
            }
            if (
                ordered_analytic_execution_meta.get("schema")
                != ORDERED_ANALYTIC_EXECUTION_SCHEMA
                or ordered_analytic_execution_meta.get("owner")
                != "Orchestrator"
                or ordered_analytic_execution_meta.get("status")
                != "PASS"
                or ordered_analytic_execution_meta.get("error_code")
                is not None
                or ordered_analytic_execution_meta.get("relation_id")
                != relation_id
                or ordered_analytic_execution_meta.get("run_id")
                != target_run
                or ordered_analytic_execution_meta.get(
                    "execution_plan_schema"
                )
                != (execution_plan_meta or {}).get("schema")
                or ordered_analytic_execution_meta.get(
                    "execution_plan_source_schema"
                )
                != (execution_plan_meta or {}).get("source_schema")
                or ordered_analytic_execution_meta.get(
                    "execution_plan_sha256"
                )
                != (execution_plan_meta or {}).get("plan_sha256")
                or ordered_analytic_execution_meta.get(
                    "execution_plan_is_order_authority"
                )
                is not True
                or ordered_analytic_execution_meta.get(
                    "execution_plan_loader_performed_execution"
                )
                is not False
                or ordered_analytic_execution_meta.get(
                    "static_analytic_stages_is_validation_reference"
                )
                is not True
                or source_sequence
                != EXECUTION_PLAN_ANALYTIC_SEQUENCE
                or native_sequence != ANALYTIC_STAGES
                or stage_pairs != expected_stage_pairs
                or int(
                    ordered_analytic_execution_meta.get(
                        "expected_stage_count"
                    )
                    or 0
                )
                != len(EXECUTION_PLAN_ANALYTIC_SEQUENCE)
                or not all(
                    bool(value)
                    for value in (
                        ordered_analytic_execution_meta.get(
                            "checks"
                        )
                        or {}
                    ).values()
                )
                or completed_source != source_sequence
                or completed_native != native_sequence
                or int(
                    ordered_analytic_execution_meta.get(
                        "last_completed_ordinal"
                    )
                    or 0
                )
                != len(native_sequence)
                or ordered_analytic_execution_meta.get(
                    "all_stages_executed"
                )
                is not True
                or ordered_analytic_execution_meta.get(
                    "ordered_execution_complete"
                )
                is not True
                or ordered_analytic_execution_meta.get(
                    "post_commit_sequence_executed_by_orchestrator"
                )
                is not False
                or ordered_analytic_execution_meta.get(
                    "legacy_post_commit_loop_outside_orchestrator_scope"
                )
                is not True
                or ordered_analytic_execution_meta.get(
                    "transactional_prepare_started"
                )
                is not True
                or durable_native_sequence != native_sequence
                or [
                    int(row["ordinal"])
                    for row in analytic_stage_rows
                ]
                != list(range(1, len(native_sequence) + 1))
                or state_native_statuses != durable_stage_statuses
            ):
                errors.append(ORDERED_ANALYTIC_EXECUTION_ERROR)

        prepare_stage = next(
            (
                row
                for row in stage_rows
                if str(row["phase"]) == "persistence"
                and str(row["stage"]) == "PREPARE"
            ),
            None,
        )
        validation_stage = next(
            (
                row
                for row in stage_rows
                if str(row["phase"]) == "persistence"
                and str(row["stage"])
                == "VALIDATE_DATES_HORIZONS_FEATURE_OUTPUTS"
            ),
            None,
        )
        transaction_stage = next(
            (
                row
                for row in stage_rows
                if str(row["phase"]) == "persistence"
                and str(row["stage"]) == "COMMIT_OR_ABORT"
            ),
            None,
        )
        first_post_commit_stage = min(
            (
                row
                for row in stage_rows
                if str(row["phase"]) == "post_commit"
            ),
            key=lambda row: int(row["ordinal"]),
            default=None,
        )
        last_analytic_stage = max(
            analytic_stage_rows,
            key=lambda row: int(row["ordinal"]),
            default=None,
        )
        if (
            prepare_row is None
            or persistence_prepare_meta is None
            or persistence_validation_meta is None
            or validation_row is None
            or persistence_transaction_row is None
            or persistence_transaction_meta is None
            or persistence_readback_row is None
            or persistence_readback_meta is None
            or health_reconciliation_row is None
            or health_reconciliation_meta is None
            or writeback_receipt_row is None
            or receipt_coherence_row is None
            or receipt_coherence_meta is None
            or idempotency_row is None
            or prepare_stage is None
            or validation_stage is None
            or transaction_stage is None
        ):
            errors.append(PERSISTENCE_VALIDATION_ERROR)
        else:
            durable_staged_writes = _decode(
                prepare_row["staged_writes_json"],
                {},
            )
            durable_component_hashes = _decode(
                prepare_row["component_hashes_json"],
                {},
            )
            durable_metadata = _decode(
                prepare_row["metadata_json"],
                {},
            )
            durable_validation_checks = _decode(
                validation_row["checks_json"],
                {},
            )
            durable_validation_failures = _decode(
                validation_row["failures_json"],
                {},
            )
            durable_validation_metadata = _decode(
                validation_row["metadata_json"],
                {},
            )
            prepare_core = {
                "schema": persistence_prepare_meta.get("schema"),
                "owner": persistence_prepare_meta.get("owner"),
                "prepare_id": persistence_prepare_meta.get(
                    "prepare_id"
                ),
                "relation_id": persistence_prepare_meta.get(
                    "relation_id"
                ),
                "run_id": persistence_prepare_meta.get("run_id"),
                "local_date": persistence_prepare_meta.get(
                    "local_date"
                ),
                "source_horizon_sequence":
                    persistence_prepare_meta.get(
                        "source_horizon_sequence"
                    ),
                "required_inputs":
                    persistence_prepare_meta.get("required_inputs"),
                "staged_writes":
                    persistence_prepare_meta.get("staged_writes"),
                "component_hashes":
                    persistence_prepare_meta.get("component_hashes"),
            }
            expected_prepare_hash = hashlib.sha256(
                _json(prepare_core).encode("utf-8")
            ).hexdigest()
            recomputed_component_hashes = {
                key: hashlib.sha256(
                    _json(durable_staged_writes[key]).encode("utf-8")
                ).hexdigest()
                for key in PERSISTENCE_PREPARE_REQUIRED_INPUTS
                if key in durable_staged_writes
            }
            prepare_stage_detail = _decode(
                prepare_stage["detail_json"],
                {},
            )
            validation_stage_detail = _decode(
                validation_stage["detail_json"],
                {},
            )
            validation_core = {
                "schema": persistence_validation_meta.get("schema"),
                "owner": persistence_validation_meta.get("owner"),
                "validation_id": persistence_validation_meta.get(
                    "validation_id"
                ),
                "prepare_id": persistence_validation_meta.get(
                    "prepare_id"
                ),
                "relation_id": persistence_validation_meta.get(
                    "relation_id"
                ),
                "run_id": persistence_validation_meta.get("run_id"),
                "status": persistence_validation_meta.get("status"),
                "checks": persistence_validation_meta.get("checks"),
                "failures": persistence_validation_meta.get("failures"),
                "source_errors":
                    persistence_validation_meta.get("source_errors"),
            }
            expected_validation_hash = hashlib.sha256(
                _json(validation_core).encode("utf-8")
            ).hexdigest()
            if (
                persistence_prepare_meta.get("schema")
                != PERSISTENCE_PREPARE_SCHEMA
                or persistence_prepare_meta.get("owner")
                != "RuntimePersistenceManager"
                or persistence_prepare_meta.get("status")
                != "READBACK_VERIFIED_PENDING_HEALTH"
                or persistence_prepare_meta.get("relation_id")
                != relation_id
                or persistence_prepare_meta.get("run_id")
                != target_run
                or persistence_prepare_meta.get("local_date")
                != str(run["local_date"])
                or int(
                    persistence_prepare_meta.get(
                        "source_horizon_sequence"
                    )
                    or 0
                )
                != int(run["source_horizon_sequence"] or 0)
                or persistence_prepare_meta.get("required_inputs")
                != PERSISTENCE_PREPARE_REQUIRED_INPUTS
                or set(durable_staged_writes)
                != set(PERSISTENCE_PREPARE_REQUIRED_INPUTS)
                or persistence_prepare_meta.get("staged_writes")
                != durable_staged_writes
                or persistence_prepare_meta.get("component_hashes")
                != durable_component_hashes
                or durable_component_hashes
                != recomputed_component_hashes
                or persistence_prepare_meta.get("prepare_sha256")
                != expected_prepare_hash
                or str(prepare_row["prepare_sha256"])
                != expected_prepare_hash
                or str(prepare_row["prepare_id"])
                != str(persistence_prepare_meta.get("prepare_id") or "")
                or str(prepare_row["status"])
                != "READBACK_VERIFIED_PENDING_HEALTH"
                or str(prepare_row["validation_status"]) != "PASS"
                or str(prepare_row["commit_decision"]) != "COMMIT"
                or not bool(prepare_row["commit_applied"])
                or not bool(prepare_row["readback_verified"])
                or persistence_prepare_meta.get("validation_status")
                != "PASS"
                or persistence_prepare_meta.get("commit_decision")
                != "COMMIT"
                or persistence_prepare_meta.get("commit_applied")
                is not True
                or persistence_prepare_meta.get("readback_verified")
                is not True
                or persistence_prepare_meta.get("metadata")
                != durable_metadata
                or durable_metadata.get(
                    "source_subengine_schema"
                )
                != PERSISTENCE_SOURCE_SUBENGINE_SCHEMA
                or durable_metadata.get(
                    "source_writeback_contract"
                )
                != PERSISTENCE_SOURCE_WRITEBACK_CONTRACT
                or durable_metadata.get("source_commit_sequence")
                != PERSISTENCE_SOURCE_COMMIT_SEQUENCE
                or durable_metadata.get(
                    "sole_runtime_commit_authority_declared"
                )
                is not True
                or durable_metadata.get(
                    "sole_runtime_commit_authority_activated"
                )
                is not True
                or durable_metadata.get(
                    "legacy_post_commit_path_still_active"
                )
                is not True
                or durable_metadata.get(
                    "commit_invariant_validation_performed"
                )
                is not True
                or durable_metadata.get(
                    "atomic_commit_or_abort_performed"
                )
                is not True
                or durable_metadata.get(
                    "post_commit_readback_performed"
                )
                is not True
                or str(prepare_stage["status"]) != "PASS"
                or int(prepare_stage["ordinal"]) != 1
                or prepare_stage_detail.get("prepare_id")
                != persistence_prepare_meta.get("prepare_id")
                or str(validation_stage["status"]) != "PASS"
                or int(validation_stage["ordinal"]) != 2
                or validation_stage_detail.get("validation_id")
                != persistence_validation_meta.get("validation_id")
                or validation_stage_detail.get("status") != "PASS"
                or validation_stage_detail.get("commit_decision")
                != "UNDECIDED"
                or validation_stage_detail.get("commit_applied")
                is not False
                or persistence_validation_meta.get("schema")
                != PERSISTENCE_VALIDATION_SCHEMA
                or persistence_validation_meta.get("owner")
                != "RuntimePersistenceManager"
                or persistence_validation_meta.get("status")
                != "PASS"
                or persistence_validation_meta.get("prepare_id")
                != persistence_prepare_meta.get("prepare_id")
                or persistence_validation_meta.get("relation_id")
                != relation_id
                or persistence_validation_meta.get("run_id")
                != target_run
                or not (
                    persistence_validation_meta.get("checks")
                )
                or not all(
                    bool(value)
                    for value in (
                        persistence_validation_meta.get("checks")
                        or {}
                    ).values()
                )
                or persistence_validation_meta.get("failures") != []
                or persistence_validation_meta.get("source_errors")
                != []
                or persistence_validation_meta.get(
                    "validation_sha256"
                )
                != expected_validation_hash
                or str(validation_row["validation_sha256"])
                != expected_validation_hash
                or str(validation_row["validation_id"])
                != str(
                    persistence_validation_meta.get("validation_id")
                    or ""
                )
                or str(validation_row["prepare_id"])
                != str(
                    persistence_prepare_meta.get("prepare_id") or ""
                )
                or str(validation_row["status"]) != "PASS"
                or durable_validation_checks
                != persistence_validation_meta.get("checks")
                or durable_validation_failures
                != {
                    "failures": [],
                    "source_errors": [],
                }
                or durable_validation_metadata
                != persistence_validation_meta.get("metadata")
                or persistence_validation_meta.get(
                    "commit_decision"
                )
                != "COMMIT"
                or persistence_validation_meta.get("commit_applied")
                is not True
                or persistence_validation_meta.get(
                    "readback_verified"
                )
                is not True
                or persistence_validation_meta.get(
                    "metadata", {}
                ).get("staged_writes_applied")
                is not True
                or persistence_validation_meta.get(
                    "metadata", {}
                ).get("atomic_commit_or_abort_performed")
                is not True
                or last_analytic_stage is None
                or first_post_commit_stage is None
                or str(last_analytic_stage["created_at"])
                > str(prepare_stage["created_at"])
                or str(prepare_stage["created_at"])
                > str(validation_stage["created_at"])
                or str(validation_stage["created_at"])
                > str(transaction_stage["created_at"])
                or str(transaction_stage["created_at"])
                > str(first_post_commit_stage["created_at"])
            ):
                errors.append(PERSISTENCE_VALIDATION_ERROR)

            transaction_component_hashes = _decode(
                persistence_transaction_row[
                    "component_hashes_json"
                ],
                {},
            )
            transaction_applied_components = _decode(
                persistence_transaction_row[
                    "applied_components_json"
                ],
                [],
            )
            transaction_before_state = _decode(
                persistence_transaction_row[
                    "before_state_json"
                ],
                {},
            )
            transaction_after_state = _decode(
                persistence_transaction_row[
                    "after_state_json"
                ],
                {},
            )
            transaction_metadata = _decode(
                persistence_transaction_row["metadata_json"],
                {},
            )
            transaction_stage_detail = _decode(
                transaction_stage["detail_json"],
                {},
            )
            transaction_core = {
                "schema":
                    persistence_transaction_meta.get("schema"),
                "owner":
                    persistence_transaction_meta.get("owner"),
                "transaction_id":
                    persistence_transaction_meta.get(
                        "transaction_id"
                    ),
                "prepare_id":
                    persistence_transaction_meta.get("prepare_id"),
                "validation_id":
                    persistence_transaction_meta.get(
                        "validation_id"
                    ),
                "relation_id":
                    persistence_transaction_meta.get(
                        "relation_id"
                    ),
                "run_id":
                    persistence_transaction_meta.get("run_id"),
                "decision":
                    persistence_transaction_meta.get("decision"),
                "status":
                    persistence_transaction_meta.get("status"),
                "prepare_sha256":
                    persistence_transaction_meta.get(
                        "prepare_sha256"
                    ),
                "validation_sha256":
                    persistence_transaction_meta.get(
                        "validation_sha256"
                    ),
                "component_hashes":
                    persistence_transaction_meta.get(
                        "component_hashes"
                    ),
                "applied_components":
                    persistence_transaction_meta.get(
                        "applied_components"
                    ),
                "before_state":
                    persistence_transaction_meta.get(
                        "before_state"
                    ),
                "after_state":
                    persistence_transaction_meta.get(
                        "after_state"
                    ),
                "error_code":
                    persistence_transaction_meta.get(
                        "error_code"
                    ),
            }
            expected_transaction_hash = hashlib.sha256(
                _json(transaction_core).encode("utf-8")
            ).hexdigest()
            current_component_state = {
                str(row["component_key"]): {
                    "run_id": str(row["run_id"]),
                    "transaction_id": str(
                        row["transaction_id"]
                    ),
                    "component_sha256": str(
                        row["component_sha256"]
                    ),
                    "state": _decode(row["state_json"], {}),
                }
                for row in committed_component_rows
            }
            latest_run_is_target = (
                str(heads["latest_run_id"] or "")
                == target_run
            )
            if (
                persistence_transaction_meta.get("schema")
                != PERSISTENCE_TRANSACTION_SCHEMA
                or persistence_transaction_meta.get("owner")
                != "RuntimePersistenceManager"
                or persistence_transaction_meta.get("decision")
                != "COMMIT"
                or persistence_transaction_meta.get("status")
                != "COMMITTED"
                or persistence_transaction_meta.get(
                    "commit_applied"
                )
                is not True
                or persistence_transaction_meta.get(
                    "readback_verified"
                )
                is not True
                or persistence_transaction_meta.get("relation_id")
                != relation_id
                or persistence_transaction_meta.get("run_id")
                != target_run
                or persistence_transaction_meta.get("prepare_id")
                != persistence_prepare_meta.get("prepare_id")
                or persistence_transaction_meta.get(
                    "validation_id"
                )
                != persistence_validation_meta.get("validation_id")
                or persistence_transaction_meta.get(
                    "prepare_sha256"
                )
                != persistence_prepare_meta.get("prepare_sha256")
                or persistence_transaction_meta.get(
                    "validation_sha256"
                )
                != persistence_validation_meta.get(
                    "validation_sha256"
                )
                or persistence_transaction_meta.get(
                    "component_hashes"
                )
                != durable_component_hashes
                or persistence_transaction_meta.get(
                    "applied_components"
                )
                != PERSISTENCE_PREPARE_REQUIRED_INPUTS
                or persistence_transaction_meta.get(
                    "transaction_sha256"
                )
                != expected_transaction_hash
                or str(
                    persistence_transaction_row[
                        "transaction_sha256"
                    ]
                )
                != expected_transaction_hash
                or str(
                    persistence_transaction_row[
                        "transaction_id"
                    ]
                )
                != str(
                    persistence_transaction_meta.get(
                        "transaction_id"
                    )
                    or ""
                )
                or str(
                    persistence_transaction_row["decision"]
                )
                != "COMMIT"
                or str(
                    persistence_transaction_row["status"]
                )
                != "COMMITTED"
                or persistence_transaction_row["error_code"]
                is not None
                or transaction_component_hashes
                != durable_component_hashes
                or transaction_applied_components
                != PERSISTENCE_PREPARE_REQUIRED_INPUTS
                or transaction_before_state
                != persistence_transaction_meta.get(
                    "before_state"
                )
                or transaction_after_state
                != persistence_transaction_meta.get(
                    "after_state"
                )
                or transaction_metadata
                != persistence_transaction_meta.get(
                    "metadata"
                )
                or persistence_transaction_meta.get(
                    "metadata", {}
                ).get("source_architecture")
                != "RC7 runtime architecture"
                or persistence_transaction_meta.get(
                    "metadata", {}
                ).get("sole_runtime_commit_authority")
                is not True
                or persistence_transaction_meta.get(
                    "metadata", {}
                ).get("raw_evidence_mutated")
                is not False
                or persistence_transaction_meta.get(
                    "metadata", {}
                ).get("full_persistence_journal_written")
                is not False
                or persistence_transaction_meta.get(
                    "metadata", {}
                ).get("post_commit_readback_performed")
                is not True
                or persistence_transaction_meta.get(
                    "metadata", {}
                ).get("retry_semantics_activated")
                is not True
                or persistence_transaction_meta.get(
                    "metadata", {}
                ).get("retry_owner")
                != "Recovery"
                or persistence_transaction_meta.get(
                    "metadata", {}
                ).get("retry_schema")
                != PERSISTENCE_RETRY_SCHEMA
                or not persistence_transaction_meta.get(
                    "metadata", {}
                ).get("idempotency_key")
                or idempotency_row is None
                or str(idempotency_row["idempotency_key"])
                != persistence_transaction_meta.get(
                    "metadata", {}
                ).get("idempotency_key")
                or str(idempotency_row["transaction_id"])
                != persistence_transaction_meta.get(
                    "transaction_id"
                )
                or str(idempotency_row["prepare_id"])
                != persistence_prepare_meta.get("prepare_id")
                or str(idempotency_row["durable_decision"])
                != "COMMIT"
                or str(idempotency_row["transaction_sha256"])
                != expected_transaction_hash
                or str(transaction_stage["status"]) != "PASS"
                or int(transaction_stage["ordinal"]) != 3
                or transaction_stage_detail.get("transaction_id")
                != persistence_transaction_meta.get("transaction_id")
                or transaction_stage_detail.get("transaction_sha256")
                != persistence_transaction_meta.get("transaction_sha256")
                or transaction_stage_detail.get("decision") != "COMMIT"
                or transaction_stage_detail.get("status") != "COMMITTED"
                or transaction_stage_detail.get("readback_verified")
                is not False
                or (
                    latest_run_is_target
                    and current_component_state
                    != persistence_transaction_meta.get(
                        "after_state"
                    )
                )
            ):
                errors.append(PERSISTENCE_TRANSACTION_ERROR)


            readback_checks = _decode(
                persistence_readback_row["checks_json"],
                {},
            )
            readback_failures = _decode(
                persistence_readback_row["failures_json"],
                [],
            )
            readback_source_errors = _decode(
                persistence_readback_row["source_errors_json"],
                [],
            )
            readback_component_hashes = _decode(
                persistence_readback_row["component_hashes_json"],
                {},
            )
            readback_metadata = _decode(
                persistence_readback_row["metadata_json"],
                {},
            )
            readback_core = {
                "schema": persistence_readback_meta.get("schema"),
                "owner": persistence_readback_meta.get("owner"),
                "readback_id":
                    persistence_readback_meta.get("readback_id"),
                "transaction_id":
                    persistence_readback_meta.get("transaction_id"),
                "prepare_id":
                    persistence_readback_meta.get("prepare_id"),
                "validation_id":
                    persistence_readback_meta.get("validation_id"),
                "relation_id":
                    persistence_readback_meta.get("relation_id"),
                "run_id": persistence_readback_meta.get("run_id"),
                "status": persistence_readback_meta.get("status"),
                "checks": persistence_readback_meta.get("checks"),
                "failures":
                    persistence_readback_meta.get("failures"),
                "source_errors":
                    persistence_readback_meta.get("source_errors"),
                "component_hashes":
                    persistence_readback_meta.get(
                        "component_hashes"
                    ),
            }
            expected_readback_hash = hashlib.sha256(
                _json(readback_core).encode("utf-8")
            ).hexdigest()
            readback_stage = next(
                (
                    row
                    for row in stage_rows
                    if str(row["phase"]) == "post_commit"
                    and str(row["stage"]) == "READBACK_VERIFY_ALL"
                ),
                None,
            )
            readback_stage_detail = (
                _decode(readback_stage["detail_json"], {})
                if readback_stage is not None
                else {}
            )
            if (
                persistence_readback_meta.get("schema")
                != PERSISTENCE_READBACK_SCHEMA
                or persistence_readback_meta.get("owner")
                != "RuntimePersistenceManager"
                or persistence_readback_meta.get("status") != "PASS"
                or persistence_readback_meta.get(
                    "readback_verified"
                )
                is not True
                or persistence_readback_meta.get("transaction_id")
                != persistence_transaction_meta.get(
                    "transaction_id"
                )
                or persistence_readback_meta.get("prepare_id")
                != persistence_prepare_meta.get("prepare_id")
                or persistence_readback_meta.get("validation_id")
                != persistence_validation_meta.get("validation_id")
                or persistence_readback_meta.get("relation_id")
                != relation_id
                or persistence_readback_meta.get("run_id")
                != target_run
                or not all(
                    bool(value)
                    for value in (
                        persistence_readback_meta.get("checks") or {}
                    ).values()
                )
                or persistence_readback_meta.get("failures") != []
                or persistence_readback_meta.get("source_errors") != []
                or persistence_readback_meta.get("component_hashes")
                != durable_component_hashes
                or persistence_readback_meta.get("readback_sha256")
                != expected_readback_hash
                or str(persistence_readback_row["readback_sha256"])
                != expected_readback_hash
                or str(persistence_readback_row["status"]) != "PASS"
                or readback_checks
                != persistence_readback_meta.get("checks")
                or readback_failures != []
                or readback_source_errors != []
                or readback_component_hashes
                != durable_component_hashes
                or readback_metadata
                != persistence_readback_meta.get("metadata")
                or persistence_readback_meta.get(
                    "metadata", {}
                ).get("all_committed_runtime_state_reread")
                is not True
                or persistence_readback_meta.get(
                    "metadata", {}
                ).get("health_reconciliation_performed")
                is not False
                or readback_stage is None
                or str(readback_stage["status"]) != "PASS"
                or readback_stage_detail != persistence_readback_meta
            ):
                errors.append(PERSISTENCE_READBACK_ERROR)


            health_component_statuses = _decode(
                health_reconciliation_row[
                    "component_statuses_json"
                ],
                {},
            )
            health_pending_live = _decode(
                health_reconciliation_row[
                    "pending_live_validation_json"
                ],
                {},
            )
            health_checks = _decode(
                health_reconciliation_row["checks_json"],
                {},
            )
            health_failures = _decode(
                health_reconciliation_row["failures_json"],
                [],
            )
            health_metadata = _decode(
                health_reconciliation_row["metadata_json"],
                {},
            )
            health_core = {
                "schema":
                    health_reconciliation_meta.get("schema"),
                "owner":
                    health_reconciliation_meta.get("owner"),
                "reconciliation_id":
                    health_reconciliation_meta.get(
                        "reconciliation_id"
                    ),
                "readback_id":
                    health_reconciliation_meta.get("readback_id"),
                "transaction_id":
                    health_reconciliation_meta.get(
                        "transaction_id"
                    ),
                "relation_id":
                    health_reconciliation_meta.get("relation_id"),
                "run_id":
                    health_reconciliation_meta.get("run_id"),
                "status":
                    health_reconciliation_meta.get("status"),
                "component_statuses":
                    health_reconciliation_meta.get(
                        "component_statuses"
                    ),
                "pending_live_validation":
                    health_reconciliation_meta.get(
                        "pending_live_validation"
                    ),
                "checks":
                    health_reconciliation_meta.get("checks"),
                "failures":
                    health_reconciliation_meta.get("failures"),
                "error_code":
                    health_reconciliation_meta.get("error_code"),
            }
            expected_health_hash = hashlib.sha256(
                _json(health_core).encode("utf-8")
            ).hexdigest()
            health_stage = next(
                (
                    row
                    for row in stage_rows
                    if str(row["phase"]) == "post_commit"
                    and str(row["stage"]) == "RECONCILE_HEALTH"
                ),
                None,
            )
            health_stage_detail = (
                _decode(health_stage["detail_json"], {})
                if health_stage is not None
                else {}
            )
            if (
                health_reconciliation_meta.get("schema")
                != HEALTH_RECONCILIATION_SCHEMA
                or health_reconciliation_meta.get("owner")
                != "HealthReconciler"
                or health_reconciliation_meta.get("status")
                != "PASS"
                or health_reconciliation_meta.get(
                    "health_reconciled"
                )
                is not True
                or health_reconciliation_meta.get("readback_id")
                != persistence_readback_meta.get("readback_id")
                or health_reconciliation_meta.get(
                    "transaction_id"
                )
                != persistence_transaction_meta.get(
                    "transaction_id"
                )
                or health_reconciliation_meta.get("relation_id")
                != relation_id
                or health_reconciliation_meta.get("run_id")
                != target_run
                or health_reconciliation_meta.get(
                    "component_statuses"
                )
                != {
                    key: "PASS_VERIFIED_READBACK"
                    for key in PERSISTENCE_PREPARE_REQUIRED_INPUTS
                }
                or set(
                    health_reconciliation_meta.get(
                        "pending_live_validation"
                    )
                    or {}
                )
                & set(PERSISTENCE_PREPARE_REQUIRED_INPUTS)
                or not all(
                    status == "PENDING_LIVE_VALIDATION"
                    for status in (
                        health_reconciliation_meta.get(
                            "pending_live_validation"
                        )
                        or {}
                    ).values()
                )
                or not all(
                    bool(value)
                    for value in (
                        health_reconciliation_meta.get("checks")
                        or {}
                    ).values()
                )
                or health_reconciliation_meta.get("failures") != []
                or health_reconciliation_meta.get("error_code")
                is not None
                or health_reconciliation_meta.get(
                    "reconciliation_sha256"
                )
                != expected_health_hash
                or str(
                    health_reconciliation_row[
                        "reconciliation_sha256"
                    ]
                )
                != expected_health_hash
                or str(
                    health_reconciliation_row["status"]
                )
                != "PASS"
                or health_reconciliation_row["error_code"]
                is not None
                or health_component_statuses
                != health_reconciliation_meta.get(
                    "component_statuses"
                )
                or health_pending_live
                != health_reconciliation_meta.get(
                    "pending_live_validation"
                )
                or health_checks
                != health_reconciliation_meta.get("checks")
                or health_failures != []
                or health_metadata
                != health_reconciliation_meta.get("metadata")
                or health_reconciliation_meta.get(
                    "metadata", {}
                ).get("receipt_coherence_reconciled")
                is not False
                or health_reconciliation_meta.get(
                    "metadata", {}
                ).get("health_state_reread_performed")
                is not True
                or health_reconciliation_meta.get(
                    "metadata", {}
                ).get("runtime_state_reread_performed")
                is not True
                or health_stage is None
                or str(health_stage["status"]) != "PASS"
                or int(health_stage["ordinal"]) != 10
                or health_stage_detail
                != health_reconciliation_meta
                or readback_stage is None
                or str(readback_stage["created_at"])
                > str(health_stage["created_at"])
            ):
                errors.append(HEALTH_RECONCILIATION_ERROR)


            receipt_coherence_checks = _decode(
                receipt_coherence_row["checks_json"],
                {},
            )
            receipt_coherence_failures = _decode(
                receipt_coherence_row["failures_json"],
                [],
            )
            receipt_coherence_metadata = _decode(
                receipt_coherence_row["metadata_json"],
                {},
            )
            receipt_payload = _decode(
                writeback_receipt_row["payload_json"],
                {},
            )
            receipt_coherence_core = {
                "schema": receipt_coherence_meta.get("schema"),
                "owner": receipt_coherence_meta.get("owner"),
                "coherence_id":
                    receipt_coherence_meta.get("coherence_id"),
                "receipt_id":
                    receipt_coherence_meta.get("receipt_id"),
                "relation_id":
                    receipt_coherence_meta.get("relation_id"),
                "run_id": receipt_coherence_meta.get("run_id"),
                "status": receipt_coherence_meta.get("status"),
                "runtime_latest_verified_receipt":
                    receipt_coherence_meta.get(
                        "runtime_latest_verified_receipt"
                    ),
                "writeback_latest_commit_receipt_id":
                    receipt_coherence_meta.get(
                        "writeback_latest_commit_receipt_id"
                    ),
                "checks": receipt_coherence_meta.get("checks"),
                "failures":
                    receipt_coherence_meta.get("failures"),
                "error_code":
                    receipt_coherence_meta.get("error_code"),
            }
            expected_receipt_coherence_hash = hashlib.sha256(
                _json(receipt_coherence_core).encode("utf-8")
            ).hexdigest()
            final_receipt_stage = next(
                (
                    row
                    for row in stage_rows
                    if str(row["phase"]) == "post_commit"
                    and str(row["stage"])
                    == "WRITE_FINAL_RUN_RECEIPT"
                ),
                None,
            )
            final_receipt_stage_detail = (
                _decode(final_receipt_stage["detail_json"], {})
                if final_receipt_stage is not None
                else {}
            )
            if (
                receipt_coherence_meta.get("schema")
                != RECEIPT_COHERENCE_SCHEMA
                or receipt_coherence_meta.get("owner")
                != "ReceiptReconciler"
                or receipt_coherence_meta.get("status") != "PASS"
                or receipt_coherence_meta.get("coherent") is not True
                or receipt_coherence_meta.get("receipt_id")
                != str(run["writeback_receipt_id"] or "")
                or receipt_coherence_meta.get("relation_id")
                != relation_id
                or receipt_coherence_meta.get("run_id")
                != target_run
                or receipt_coherence_meta.get(
                    "runtime_latest_verified_receipt"
                )
                != str(run["writeback_receipt_id"] or "")
                or receipt_coherence_meta.get(
                    "writeback_latest_commit_receipt_id"
                )
                != str(heads["latest_writeback_receipt_id"] or "")
                or receipt_coherence_meta.get(
                    "runtime_latest_verified_receipt"
                )
                != receipt_coherence_meta.get(
                    "writeback_latest_commit_receipt_id"
                )
                or not all(
                    bool(value)
                    for value in (
                        receipt_coherence_meta.get("checks") or {}
                    ).values()
                )
                or receipt_coherence_meta.get("failures") != []
                or receipt_coherence_meta.get("error_code")
                is not None
                or receipt_coherence_meta.get("coherence_sha256")
                != expected_receipt_coherence_hash
                or str(
                    receipt_coherence_row["coherence_sha256"]
                )
                != expected_receipt_coherence_hash
                or str(receipt_coherence_row["status"]) != "PASS"
                or receipt_coherence_row["error_code"] is not None
                or receipt_coherence_checks
                != receipt_coherence_meta.get("checks")
                or receipt_coherence_failures != []
                or receipt_coherence_metadata
                != receipt_coherence_meta.get("metadata")
                or str(writeback_receipt_row["status"]) != "PASS"
                or receipt_payload.get("receipt_coherence")
                != receipt_coherence_meta
                or final_receipt_stage is None
                or int(final_receipt_stage["ordinal"]) != 11
                or str(final_receipt_stage["status"]) != "PASS"
                or final_receipt_stage_detail
                != receipt_coherence_meta
                or health_stage is None
                or str(health_stage["created_at"])
                > str(final_receipt_stage["created_at"])
            ):
                errors.append(RECEIPT_COHERENCE_ERROR)


            if persistence_journal_meta is None or len(journal_rows) != 2:
                errors.append(PERSISTENCE_JOURNAL_ERROR)
            else:
                journal_entries = []
                journal_chain_ok = True
                expected_previous_hash = (
                    str(previous_journal_row["entry_sha256"])
                    if previous_journal_row is not None
                    else None
                )
                previous_sequence = (
                    int(previous_journal_row["sequence"])
                    if previous_journal_row is not None
                    else 0
                )
                for row in journal_rows:
                    record = _decode(row["record_json"], {})
                    entry_core = {
                        "schema": PERSISTENCE_JOURNAL_SCHEMA,
                        "owner": "Journal",
                        "entry_id": str(row["entry_id"]),
                        "relation_id": str(row["relation_id"]),
                        "run_id": str(row["run_id"]),
                        "sequence": int(row["sequence"]),
                        "record_type":
                            str(row["record_type"]),
                        "receipt_id":
                            str(row["receipt_id"] or ""),
                        "transaction_id":
                            str(row["transaction_id"] or ""),
                        "status": str(row["status"]),
                        "record": record,
                        "previous_entry_sha256": (
                            str(row["previous_entry_sha256"])
                            if row["previous_entry_sha256"]
                            is not None
                            else None
                        ),
                    }
                    expected_entry_hash = hashlib.sha256(
                        _json(entry_core).encode("utf-8")
                    ).hexdigest()
                    if (
                        int(row["sequence"]) != previous_sequence + 1
                        or entry_core["previous_entry_sha256"]
                        != expected_previous_hash
                        or str(row["entry_sha256"])
                        != expected_entry_hash
                    ):
                        journal_chain_ok = False
                    journal_entries.append(
                        {
                            **entry_core,
                            "entry_sha256":
                                str(row["entry_sha256"]),
                            "created_at": str(row["created_at"]),
                        }
                    )
                    previous_sequence = int(row["sequence"])
                    expected_previous_hash = str(
                        row["entry_sha256"]
                    )

                commit_record = journal_entries[0]["record"]
                verification_record = (
                    journal_entries[1]["record"]
                )
                journal_checks = (
                    verification_record.get("checks") or {}
                )
                if (
                    persistence_journal_meta.get("schema")
                    != PERSISTENCE_JOURNAL_SCHEMA
                    or persistence_journal_meta.get("owner")
                    != "Journal"
                    or persistence_journal_meta.get("status")
                    != "PASS"
                    or persistence_journal_meta.get("relation_id")
                    != relation_id
                    or persistence_journal_meta.get("run_id")
                    != target_run
                    or persistence_journal_meta.get("receipt_id")
                    != str(run["writeback_receipt_id"] or "")
                    or persistence_journal_meta.get(
                        "transaction_id"
                    )
                    != persistence_transaction_meta.get(
                        "transaction_id"
                    )
                    or persistence_journal_meta.get("append_only")
                    is not True
                    or persistence_journal_meta.get(
                        "record_types"
                    )
                    != [
                        "COMMIT_RECEIPT",
                        "READBACK_VERIFICATION",
                    ]
                    or persistence_journal_meta.get("entry_count")
                    != 2
                    or persistence_journal_meta.get("entries")
                    != journal_entries
                    or persistence_journal_meta.get(
                        "latest_sequence"
                    )
                    != journal_entries[-1]["sequence"]
                    or persistence_journal_meta.get(
                        "latest_entry_sha256"
                    )
                    != journal_entries[-1]["entry_sha256"]
                    or persistence_journal_meta.get("source_log")
                    != "GE_Persistence_Journal.jsonl"
                    or persistence_journal_meta.get(
                        "retry_semantics_activated"
                    )
                    is not True
                    or persistence_journal_meta.get(
                        "retry_semantics_owner"
                    )
                    != "Recovery"
                    or not journal_chain_ok
                    or journal_entries[0]["record_type"]
                    != "COMMIT_RECEIPT"
                    or journal_entries[1]["record_type"]
                    != "READBACK_VERIFICATION"
                    or journal_entries[0]["status"]
                    != "VERIFIED"
                    or journal_entries[1]["status"]
                    != "VERIFIED"
                    or commit_record.get("commit_receipt_id")
                    != str(run["writeback_receipt_id"] or "")
                    or commit_record.get("transaction_id")
                    != persistence_transaction_meta.get(
                        "transaction_id"
                    )
                    or commit_record.get("transaction_sha256")
                    != persistence_transaction_meta.get(
                        "transaction_sha256"
                    )
                    or commit_record.get("readback_sha256")
                    != persistence_readback_meta.get(
                        "readback_sha256"
                    )
                    or commit_record.get(
                        "reconciliation_sha256"
                    )
                    != health_reconciliation_meta.get(
                        "reconciliation_sha256"
                    )
                    or commit_record.get("coherence_sha256")
                    != receipt_coherence_meta.get(
                        "coherence_sha256"
                    )
                    or verification_record.get(
                        "verifies_commit_receipt_id"
                    )
                    != str(run["writeback_receipt_id"] or "")
                    or verification_record.get("status")
                    != "VERIFIED"
                    or verification_record.get("commit_entry_id")
                    != journal_entries[0]["entry_id"]
                    or verification_record.get(
                        "commit_entry_sha256"
                    )
                    != journal_entries[0]["entry_sha256"]
                    or not journal_checks
                    or not all(
                        bool(value)
                        for value in journal_checks.values()
                    )
                    or set(
                        commit_record.get(
                            "remaining_live_gates"
                        )
                        or []
                    )
                    != set(
                        health_reconciliation_meta.get(
                            "pending_live_validation"
                        )
                        or {}
                    )
                    or set(
                        verification_record.get(
                            "remaining_live_gates"
                        )
                        or []
                    )
                    != set(
                        health_reconciliation_meta.get(
                            "pending_live_validation"
                        )
                        or {}
                    )
                ):
                    errors.append(PERSISTENCE_JOURNAL_ERROR)


        if boot_manifest_meta is None:
            errors.append("MSC-RC-BOOT-MANIFEST-001")
        else:
            embedded_manifest = boot_manifest_meta.get("manifest")
            embedded_hash = (
                hashlib.sha256(
                    _json(embedded_manifest).encode("utf-8")
                ).hexdigest()
                if isinstance(embedded_manifest, dict)
                else None
            )
            if (
                boot_manifest_meta.get("schema")
                != BOOT_MANIFEST_SCHEMA
                or boot_manifest_meta.get("owner") != "BootLoader"
                or boot_manifest_meta.get("status") != "PASS"
                or boot_manifest_meta.get("source_schema")
                != BOOT_MANIFEST_SOURCE_SCHEMA
                or embedded_hash
                != boot_manifest_meta.get("manifest_sha256")
                or set(
                    boot_manifest_meta.get("runtime_services") or []
                )
                != BOOT_MANIFEST_REQUIRED_SERVICES
                or set(
                    (
                        boot_manifest_meta.get(
                            "required_runtime_files"
                        )
                        or {}
                    ).keys()
                )
                != BOOT_MANIFEST_REQUIRED_FILE_KEYS
                or boot_manifest_meta.get("boot_sequence")
                != BOOT_MANIFEST_REQUIRED_SEQUENCE
                or boot_manifest_meta.get("execution_plan_loaded")
                is not False
                or boot_manifest_meta.get("feature_registry_loaded")
                is not False
                or boot_manifest_meta.get(
                    "required_dependencies_verified"
                )
                is not False
                or boot_manifest_meta.get(
                    "manifest_loader_executes_declared_sequence"
                )
                is not False
                or boot_manifest_meta.get(
                    "manifest_loader_mutates_analytic_state"
                )
                is not False
            ):
                errors.append("MSC-RC-BOOT-MANIFEST-001")

        if execution_plan_meta is None:
            errors.append("MSC-RC-EXECUTION-PLAN-001")
        else:
            embedded_plan = execution_plan_meta.get("plan")
            embedded_hash = (
                hashlib.sha256(
                    _json(embedded_plan).encode("utf-8")
                ).hexdigest()
                if isinstance(embedded_plan, dict)
                else None
            )
            if (
                execution_plan_meta.get("schema")
                != EXECUTION_PLAN_SCHEMA
                or execution_plan_meta.get("owner") != "BootLoader"
                or execution_plan_meta.get("status") != "PASS"
                or execution_plan_meta.get("source_schema")
                != EXECUTION_PLAN_SOURCE_SCHEMA
                or execution_plan_meta.get("source_reference")
                != "Config/GE_Execution_Plan.json"
                or execution_plan_meta.get("source_file_sha256")
                != EXECUTION_PLAN_SOURCE_SHA256
                or execution_plan_meta.get("source_file_bytes")
                != EXECUTION_PLAN_SOURCE_BYTES
                or execution_plan_meta.get("recovered_source_bytes")
                != EXECUTION_PLAN_SOURCE_BYTES
                or execution_plan_meta.get("recovered_source_sha256")
                != EXECUTION_PLAN_SOURCE_SHA256
                or embedded_hash
                != execution_plan_meta.get("plan_sha256")
                or execution_plan_meta.get("template_date")
                != "2026-09-15"
                or execution_plan_meta.get(
                    "template_date_is_runtime_date"
                )
                is not False
                or execution_plan_meta.get("hard_gate", {}).get(
                    "required_steps"
                )
                != EXECUTION_PLAN_HARD_GATE_STEPS
                or execution_plan_meta.get("analytic_sequence")
                != EXECUTION_PLAN_ANALYTIC_SEQUENCE
                or execution_plan_meta.get("post_commit_sequence")
                != EXECUTION_PLAN_POST_COMMIT_SEQUENCE
                or execution_plan_meta.get("native_runtime_compatible")
                is not True
                or execution_plan_meta.get("plan_loaded") is not True
                or execution_plan_meta.get("plan_is_execution_authority")
                is not False
                or execution_plan_meta.get(
                    "analytics_gate_enforced_by_loader"
                )
                is not False
                or execution_plan_meta.get(
                    "ordered_analytic_execution_performed_by_loader"
                )
                is not False
                or execution_plan_meta.get("feature_registry_loaded")
                is not False
                or execution_plan_meta.get("features_dispatched")
                is not False
            ):
                errors.append("MSC-RC-EXECUTION-PLAN-001")

        if feature_registry_meta is None:
            errors.append("MSC-RC-FEATURE-REGISTRY-001")
        else:
            embedded_registry = feature_registry_meta.get("registry")
            embedded_hash = (
                hashlib.sha256(
                    _json(embedded_registry).encode("utf-8")
                ).hexdigest()
                if isinstance(embedded_registry, dict)
                else None
            )
            if (
                feature_registry_meta.get("schema")
                != FEATURE_REGISTRY_SCHEMA
                or feature_registry_meta.get("owner")
                != "FeatureRuntimeManager"
                or feature_registry_meta.get("status") != "PASS"
                or feature_registry_meta.get("source_schema")
                != FEATURE_REGISTRY_SOURCE_SCHEMA
                or feature_registry_meta.get("source_reference")
                != "Config/GE_Feature_Registry.json"
                or feature_registry_meta.get("source_file_sha256")
                != FEATURE_REGISTRY_SOURCE_SHA256
                or feature_registry_meta.get("source_file_bytes")
                != FEATURE_REGISTRY_SOURCE_BYTES
                or feature_registry_meta.get("recovered_source_sha256")
                != FEATURE_REGISTRY_SOURCE_SHA256
                or feature_registry_meta.get("recovered_source_bytes")
                != FEATURE_REGISTRY_SOURCE_BYTES
                or embedded_hash
                != feature_registry_meta.get("registry_sha256")
                or feature_registry_meta.get("registry_status")
                != "ACTIVE"
                or feature_registry_meta.get("feature_count")
                != len(FEATURE_REGISTRY)
                or feature_registry_meta.get("enabled_feature_count")
                != len(FEATURE_REGISTRY)
                or set(
                    feature_registry_meta.get("enabled_feature_keys") or []
                )
                != set(FEATURE_REGISTRY)
                or feature_registry_meta.get("policy", {}).get(
                    "allowed_no_data_statuses"
                )
                != FEATURE_REGISTRY_ALLOWED_NO_DATA_STATUSES
                or feature_registry_meta.get(
                    "native_runtime_compatible"
                )
                is not True
                or feature_registry_meta.get(
                    "loaded_after_boot_receipt"
                )
                is not True
                or feature_registry_meta.get(
                    "loaded_before_analytic_sequence"
                )
                is not True
                or feature_registry_meta.get("registry_loaded")
                is not True
                or feature_registry_meta.get(
                    "registry_is_dispatch_authority"
                )
                is not True
                or feature_registry_meta.get(
                    "dispatch_authority_stage"
                )
                != "DISPATCH_ENABLED_FEATURES"
                or feature_registry_meta.get(
                    "features_dispatched_by_loader"
                )
                is not False
                or feature_registry_meta.get(
                    "missing_data_status_emission_performed_by_loader"
                )
                is not False
            ):
                errors.append("MSC-RC-FEATURE-REGISTRY-001")

        if feature_dispatch_meta is None:
            errors.append("MSC-RC-FEATURE-DISPATCH-001")
        else:
            enabled_keys = list(
                (feature_registry_meta or {}).get(
                    "enabled_feature_keys"
                )
                or []
            )
            persisted_feature_keys = [
                str(row["feature_key"])
                for row in feature_rows
            ]
            if (
                feature_dispatch_meta.get("schema")
                != FEATURE_DISPATCH_SCHEMA
                or feature_dispatch_meta.get("owner")
                != "FeatureRuntimeManager"
                or feature_dispatch_meta.get("run_id") != target_run
                or feature_dispatch_meta.get("status") != "PASS"
                or feature_dispatch_meta.get("registry_sha256")
                != (feature_registry_meta or {}).get(
                    "registry_sha256"
                )
                or feature_dispatch_meta.get(
                    "registry_is_dispatch_authority"
                )
                is not True
                or feature_dispatch_meta.get(
                    "static_registry_used_as_dispatch_authority"
                )
                is not False
                or feature_dispatch_meta.get(
                    "dispatch_occurs_at_analytic_stage"
                )
                != "DISPATCH_ENABLED_FEATURES"
                or feature_dispatch_meta.get(
                    "missing_data_policy_applied_by_dispatch"
                )
                is not True
                or feature_dispatch_meta.get(
                    "no_data_status_synthesized_by_dispatch"
                )
                is not True
                or feature_dispatch_meta.get("silent_omission")
                is not False
                or feature_dispatch_meta.get(
                    "all_enabled_features_invoked"
                )
                is not True
                or feature_dispatch_meta.get(
                    "all_enabled_features_persisted"
                )
                is not True
                or feature_dispatch_meta.get(
                    "enabled_feature_keys"
                )
                != enabled_keys
                or feature_dispatch_meta.get(
                    "completed_feature_keys"
                )
                != enabled_keys
                or feature_dispatch_meta.get(
                    "persisted_feature_keys"
                )
                != enabled_keys
                or int(
                    feature_dispatch_meta.get(
                        "completed_feature_count"
                    )
                    or 0
                )
                != len(enabled_keys)
                or set(persisted_feature_keys) != set(enabled_keys)
                or len(persisted_feature_keys) != len(enabled_keys)
            ):
                errors.append("MSC-RC-FEATURE-DISPATCH-001")
            else:
                compatibility = (
                    feature_registry_meta.get(
                        "native_compatibility"
                    )
                    or {}
                )
                for row in feature_rows:
                    key = str(row["feature_key"])
                    spec = compatibility.get(key) or {}
                    output = _decode(row["output_json"], {})
                    if (
                        str(row["owner"])
                        != str(spec.get("native_owner") or "")
                        or str(row["dashboard_section"])
                        != str(spec.get("dashboard_section") or "")
                        or output.get("feature_registry_sha256")
                        != feature_registry_meta.get(
                            "registry_sha256"
                        )
                        or output.get(
                            "feature_output_is_independent_evidence"
                        )
                        is not False
                        or output.get("feature_source_role")
                        != spec.get("source_role")
                        or output.get("feature_source_owner")
                        != spec.get("source_owner")
                    ):
                        errors.append(
                            "MSC-RC-FEATURE-DISPATCH-001"
                        )
                        break
                    no_data = output.get("missing_data_status")
                    if (
                        not isinstance(no_data, dict)
                        or no_data.get("schema")
                        != NO_DATA_STATUS_SCHEMA
                        or no_data.get("source_schema")
                        != DASHBOARD_SOURCE_SCHEMA
                        or no_data.get("scope") != "feature"
                        or no_data.get("status")
                        != str(row["status"])
                        or no_data.get("silent_omission") is not False
                        or no_data.get("prose_only_substitution")
                        is not False
                        or (
                            no_data.get("required_value_available")
                            is False
                            and no_data.get("lifecycle_deferred")
                            is not True
                            and str(row["status"])
                            not in NO_DATA_ALLOWED_STATUSES
                        )
                    ):
                        errors.append("MSC-RC-NO-DATA-001")
                        break

        dashboard_by_key = {
            str(row["section_key"]): row
            for row in dashboard_rows
        }
        if set(dashboard_by_key) != set(DASHBOARD_SECTIONS):
            errors.append("MSC-RC-DASH-CONTRACT-015")
        else:
            for section, row in dashboard_by_key.items():
                payload = _decode(row["payload_json"], {})
                no_data = payload.get("missing_data_status")
                if (
                    not isinstance(no_data, dict)
                    or no_data.get("schema")
                    != NO_DATA_STATUS_SCHEMA
                    or no_data.get("source_schema")
                    != DASHBOARD_SOURCE_SCHEMA
                    or no_data.get("scope") != "dashboard"
                    or no_data.get("status")
                    != str(row["status"])
                    or no_data.get("silent_omission") is not False
                    or no_data.get("prose_only_substitution")
                    is not False
                    or (
                        str(row["status"]) != "PASS"
                        and str(row["status"])
                        not in NO_DATA_ALLOWED_STATUSES
                    )
                    or (
                        no_data.get("required_value_available")
                        is False
                        and no_data.get("lifecycle_deferred")
                        is not True
                        and str(row["status"])
                        not in NO_DATA_ALLOWED_STATUSES
                    )
                ):
                    errors.append("MSC-RC-NO-DATA-001")
                    break

        if no_data_report_meta is None:
            errors.append("MSC-RC-NO-DATA-001")
        else:
            expected_feature_entries = {
                str(row["feature_key"]): _decode(
                    row["output_json"],
                    {},
                ).get("missing_data_status")
                for row in feature_rows
            }
            expected_dashboard_entries = {
                section: _decode(
                    row["payload_json"],
                    {},
                ).get("missing_data_status")
                for section, row in dashboard_by_key.items()
                if section != "FINAL_RUN_RECEIPT"
            }
            feature_missing = sorted(
                key
                for key, value in expected_feature_entries.items()
                if isinstance(value, dict)
                and value.get("missing_data") is True
            )
            dashboard_missing = sorted(
                key
                for key, value in expected_dashboard_entries.items()
                if isinstance(value, dict)
                and value.get("missing_data") is True
            )
            if (
                no_data_report_meta.get("schema")
                != NO_DATA_REPORT_SCHEMA
                or no_data_report_meta.get("owner")
                != "MissingDataPolicy"
                or no_data_report_meta.get("source_schema")
                != DASHBOARD_SOURCE_SCHEMA
                or no_data_report_meta.get(
                    "source_silent_omission_error"
                )
                != DASHBOARD_SOURCE_SILENT_OMISSION_ERROR
                or no_data_report_meta.get("allowed_statuses")
                != NO_DATA_ALLOWED_STATUSES
                or no_data_report_meta.get(
                    "every_dashboard_section_required"
                )
                is not True
                or no_data_report_meta.get(
                    "prose_only_substitution_forbidden"
                )
                is not True
                or no_data_report_meta.get(
                    "silent_omission_forbidden"
                )
                is not True
                or no_data_report_meta.get("feature_entries")
                != expected_feature_entries
                or no_data_report_meta.get("dashboard_entries")
                != expected_dashboard_entries
                or no_data_report_meta.get("feature_missing_keys")
                != feature_missing
                or no_data_report_meta.get(
                    "dashboard_missing_sections"
                )
                != dashboard_missing
                or int(
                    no_data_report_meta.get("feature_missing_count")
                    or 0
                )
                != len(feature_missing)
                or int(
                    no_data_report_meta.get("dashboard_missing_count")
                    or 0
                )
                != len(dashboard_missing)
                or no_data_report_meta.get(
                    "lifecycle_deferred_sections"
                )
                != ["FINAL_RUN_RECEIPT"]
                or no_data_report_meta.get(
                    "explicit_status_emission_complete"
                )
                is not True
            ):
                errors.append("MSC-RC-NO-DATA-001")

        with self.store.connect() as c:
            daily_state_row = c.execute(
                """
                SELECT * FROM relational_daily_states
                WHERE relation_id=? AND local_date=?
                """,
                (relation_id, str(run["local_date"] or "")),
            ).fetchone()
        if daily_state_row is None:
            errors.append("MSC-RC-DAILY-STATE-001")
            persisted_daily_state = None
        else:
            persisted_daily_state = self._daily_state_item(daily_state_row)
            if (
                daily_state_meta is None
                or daily_state_meta.get("schema") != DAILY_STATE_SCHEMA
                or str(daily_state_meta.get("daily_state_id") or "")
                != str(persisted_daily_state.get("daily_state_id") or "")
                or persisted_daily_state.get("status")
                not in {"OPEN", "CLOSED"}
                or (
                    rollover is not None
                    and rollover.get("current_day_status")
                    != persisted_daily_state.get("status")
                )
            ):
                errors.append("MSC-RC-DAILY-STATE-001")
        with self.store.connect() as c:
            event_register_row = c.execute(
                """
                SELECT *
                FROM relational_current_day_event_registers
                WHERE relation_id=? AND local_date=?
                """,
                (relation_id, str(run["local_date"] or "")),
            ).fetchone()
        if event_register_row is None:
            errors.append("MSC-RC-EVENT-REGISTER-001")
            persisted_event_register = None
        else:
            persisted_event_register = self._event_register_item(
                event_register_row
            )
            packet_index = persisted_event_register.get("packet_index") or []
            index_cursor = max(
                [
                    int(item.get("ingest_sequence") or 0)
                    for item in packet_index
                    if isinstance(item, dict)
                ],
                default=0,
            )
            invalid_day_packet = any(
                not isinstance(item, dict)
                or str(item.get("event_time") or "")[:10]
                != str(run["local_date"] or "")
                for item in packet_index
            )
            if (
                event_register_meta is None
                or event_register_meta.get("schema")
                != EVENT_REGISTER_SCHEMA
                or str(event_register_meta.get("event_register_id") or "")
                != str(
                    persisted_event_register.get("event_register_id") or ""
                )
                or persisted_event_register.get("status")
                not in {"OPEN", "CLOSED"}
                or (
                    persisted_daily_state is not None
                    and persisted_event_register.get("status")
                    != persisted_daily_state.get("status")
                )
                or int(
                    persisted_event_register.get(
                        "processed_horizon_sequence"
                    )
                    or 0
                )
                > int(
                    persisted_event_register.get(
                        "packet_cursor_sequence"
                    )
                    or 0
                )
                or index_cursor
                != int(
                    persisted_event_register.get(
                        "packet_cursor_sequence"
                    )
                    or 0
                )
                or invalid_day_packet
            ):
                errors.append("MSC-RC-EVENT-REGISTER-001")
        accepted_artifact_statuses = {
            "COMPLETE",
            "PROMOTED",
            "CURRENT",
            "VALIDATED",
        }
        if (
            artifact_resolution_meta is None
            or artifact_resolution_meta.get("schema")
            != ARTIFACT_RESOLVER_SCHEMA
            or artifact_resolution_meta.get("owner") != "ArtifactResolver"
            or artifact_resolution_meta.get("relation_id") != relation_id
            or str(artifact_resolution_meta.get("local_date") or "")
            != str(run["local_date"] or "")
            or artifact_resolution_meta.get("status") == "BLOCKED"
            or artifact_resolution_meta.get("blocking_keys")
            not in ([], None)
            or artifact_resolution_meta.get("filesystem_mtime_used")
            is not False
            or artifact_resolution_meta.get(
                "registration_time_is_not_version_authority"
            )
            is not True
            or artifact_resolution_meta.get(
                "missing_required_artifact_falls_back_to_stale"
            )
            is not False
            or artifact_resolution_meta.get(
                "stale_runtime_pointer_rewritten"
            )
            is not False
            or artifact_resolution_meta.get(
                "stale_runtime_head_self_heal_performed"
            )
            is not False
        ):
            errors.append("MSC-RC-ARTIFACT-STALE-001")
        else:
            selected_artifacts = (
                artifact_resolution_meta.get("selected") or {}
            )
            with self.store.connect() as c:
                for artifact_key, selected in selected_artifacts.items():
                    artifact_id = str(
                        (selected or {}).get("artifact_id") or ""
                    )
                    persisted = c.execute(
                        """
                        SELECT * FROM relational_runtime_artifact_catalog
                        WHERE artifact_id=? AND relation_id=?
                        """,
                        (artifact_id, relation_id),
                    ).fetchone()
                    if (
                        persisted is None
                        or str(persisted["artifact_key"])
                        != str(artifact_key)
                        or str(persisted["version"])
                        != str((selected or {}).get("version") or "")
                        or str(persisted["compatibility_marker"])
                        != "COMPATIBLE"
                        or str(persisted["status"])
                        not in accepted_artifact_statuses
                    ):
                        errors.append("MSC-RC-ARTIFACT-STALE-001")
                        break

        if (
            stale_head_heal_meta is None
            or stale_head_heal_meta.get("schema")
            != STALE_HEAD_SELF_HEAL_SCHEMA
            or stale_head_heal_meta.get("owner") != "CurrentHeadResolver"
            or stale_head_heal_meta.get("status")
            not in {
                "HEALED",
                "CURRENT",
                "NO_OP_INITIALIZE",
                "NO_OP_NO_AUTHORITATIVE_FORMAL",
            }
            or bool(stale_head_heal_meta.get("performed"))
            != (stale_head_heal_meta.get("status") == "HEALED")
            or stale_head_heal_meta.get("absence_inferred_from_stale_pointer")
            is not False
            or stale_head_heal_meta.get("local_date_rewritten") is not False
            or stale_head_heal_meta.get("timeline_pointer_rewritten")
            is not False
            or stale_head_heal_meta.get("live_wall_pointer_rewritten")
            is not False
            or stale_head_heal_meta.get("master_wall_pointer_rewritten")
            is not False
            or (
                canonical_heads_meta is not None
                and bool(
                    canonical_heads_meta.get(
                        "stale_runtime_head_self_heal_performed"
                    )
                )
                != bool(stale_head_heal_meta.get("performed"))
            )
            or (
                canonical_heads_meta is not None
                and canonical_heads_meta.get(
                    "stale_runtime_head_self_heal"
                )
                != stale_head_heal_meta
            )
        ):
            errors.append("MSC-RC-STALE-RUNTIME-HEAD-001")
        elif stale_head_heal_meta.get("status") == "HEALED":
            repair_id = str(
                stale_head_heal_meta.get("repair_id") or ""
            )
            with self.store.connect() as c:
                repair = c.execute(
                    """
                    SELECT * FROM relational_runtime_head_repairs
                    WHERE repair_id=? AND relation_id=?
                    """,
                    (repair_id, relation_id),
                ).fetchone()
            if (
                repair is None
                or str(repair["pointer_key"]) != "formal_eod_close_id"
                or str(repair["authoritative_head_id"])
                != str(stale_head_heal_meta.get("pointer_after") or "")
                or str(repair["authoritative_head_date"])
                != str(
                    stale_head_heal_meta.get("pointer_after_date") or ""
                )
                or str(repair["trigger_run_id"]) != target_run
                or str(repair["source_error_code"])
                != "AUDIT-STALE-RUNTIME-HEAD-002"
            ):
                errors.append("MSC-RC-STALE-RUNTIME-HEAD-001")

        required_head_keys = {
            "formal_eod",
            "current_timeline",
            "current_live_wall",
            "master_wall_overlay",
            "weekly_goal",
            "calibration",
            "simulator",
            "action",
        }
        if (
            canonical_heads_meta is None
            or canonical_heads_meta.get("schema") != CURRENT_HEADS_SCHEMA
            or canonical_heads_meta.get("owner") != "CurrentHeadResolver"
            or str(canonical_heads_meta.get("relation_local_date") or "")
            != str(run["local_date"] or "")
            or set(canonical_heads_meta.get("required_head_keys") or [])
            != required_head_keys
            or set((canonical_heads_meta.get("heads") or {}).keys())
            != required_head_keys
            or any(
                not isinstance(value, dict)
                or value.get("status") not in {"RESOLVED", "NO_HEAD"}
                or value.get("head_key") != key
                or (
                    value.get("status") == "RESOLVED"
                    and not str(value.get("head_id") or "").strip()
                )
                or (
                    value.get("status") == "NO_HEAD"
                    and value.get("head_id") is not None
                )
                for key, value in (
                    canonical_heads_meta.get("heads") or {}
                ).items()
            )
            or canonical_heads_meta.get("resolution_complete") is not True
            or canonical_heads_meta.get("missing_heads_are_explicit")
            is not True
            or canonical_heads_meta.get("supersession_history_included")
            is not True
        ):
            errors.append("MSC-RC-CURRENT-HEADS-001")
        else:
            persisted_formal = (
                canonical_heads_meta["heads"]["formal_eod"]
            )
            persisted_timeline = (
                canonical_heads_meta["heads"]["current_timeline"]
            )
            persisted_overlay = (
                canonical_heads_meta["heads"]["master_wall_overlay"]
            )
            is_latest_runtime_run = (
                str(heads["latest_run_id"] or "") == target_run
            )
            if is_latest_runtime_run and (
                str(heads["formal_eod_close_id"] or "")
                != str(persisted_formal.get("head_id") or "")
                or int(heads["latest_event_sequence"] or 0)
                != int(
                    persisted_timeline.get("detail", {}).get(
                        "ingest_sequence"
                    )
                    or 0
                )
                or str(heads["latest_snapshot_id"] or "")
                != str(persisted_overlay.get("head_id") or "")
            ):
                errors.append("MSC-RC-CURRENT-HEADS-001")

        if (
            head_supersession_meta is None
            or head_supersession_meta.get("schema")
            != HEAD_SUPERSESSION_SCHEMA
            or head_supersession_meta.get("owner")
            != "CurrentHeadResolver"
            or head_supersession_meta.get("relation_id") != relation_id
            or head_supersession_meta.get("run_id") != target_run
            or head_supersession_meta.get("append_only_history")
            is not True
            or head_supersession_meta.get(
                "initial_assignment_is_not_supersession"
            )
            is not True
            or head_supersession_meta.get(
                "same_head_reboot_creates_supersession"
            )
            is not False
            or head_supersession_meta.get(
                "no_head_erases_prior_resolved_lineage"
            )
            is not False
        ):
            errors.append("MSC-RC-HEAD-SUPERSESSION-001")
        else:
            with self.store.connect() as c:
                state_rows = c.execute(
                    """
                    SELECT * FROM relational_canonical_head_state
                    WHERE relation_id=?
                    """,
                    (relation_id,),
                ).fetchall()
                state_by_key = {
                    str(row["head_key"]): dict(row)
                    for row in state_rows
                }
                run_supersessions = c.execute(
                    """
                    SELECT * FROM relational_head_supersessions
                    WHERE relation_id=? AND trigger_run_id=?
                    ORDER BY created_at,supersession_id
                    """,
                    (relation_id, target_run),
                ).fetchall()
            for head_key, resolved in (
                canonical_heads_meta.get("heads") or {}
            ).items():
                if resolved.get("status") != "RESOLVED":
                    continue
                resolved_head_id = str(
                    resolved.get("head_id") or ""
                )
                persisted = state_by_key.get(head_key)
                is_current = (
                    persisted is not None
                    and str(persisted.get("head_id") or "")
                    == resolved_head_id
                )
                if not is_current:
                    with self.store.connect() as c:
                        historical = c.execute(
                            """
                            SELECT 1
                            FROM relational_head_supersessions
                            WHERE relation_id=? AND head_key=?
                              AND superseded_head_id=?
                            LIMIT 1
                            """,
                            (
                                relation_id,
                                head_key,
                                resolved_head_id,
                            ),
                        ).fetchone()
                    if historical is None:
                        errors.append(
                            "MSC-RC-HEAD-SUPERSESSION-001"
                        )
                        break
            expected_supersession_ids = {
                str(item.get("supersession_id") or "")
                for item in (
                    head_supersession_meta.get("supersessions") or []
                )
                if str(item.get("supersession_id") or "")
            }
            actual_supersession_ids = {
                str(row["supersession_id"])
                for row in run_supersessions
            }
            if expected_supersession_ids != actual_supersession_ids:
                errors.append("MSC-RC-HEAD-SUPERSESSION-001")

        resolved_heads = self._latest_heads(
            relation_id,
            str(run["local_date"] or ""),
        )
        prior_resolution = resolved_heads.get("prior_formal_eod_resolution")
        if prior_resolution is not None:
            selected_date = str(
                prior_resolution.get("selected_close_date") or ""
            )
            if (
                prior_resolution.get("schema")
                != PRIOR_FORMAL_EOD_SCHEMA
                or (
                    selected_date
                    and selected_date >= str(run["local_date"] or "")
                )
                or prior_resolution.get(
                    "late_evidence_rewrites_formal_close"
                )
                is not False
            ):
                errors.append("MSC-RC-PRIOR-EOD-001")
        if (
            rollover is None
            or rollover.get("schema") != DAY_ROLLOVER_SCHEMA
            or str(rollover.get("target_local_date") or "")
            != str(run["local_date"] or "")
            or rollover.get("prior_day_evidence_backfilled") is not False
        ):
            errors.append("MSC-RC-DAY-ROLLOVER-001")
        if str(heads["latest_boot_receipt_id"] or "") != str(run["boot_receipt_id"] or ""):
            errors.append(RECEIPT_COHERENCE_ERROR)
        if str(heads["latest_writeback_receipt_id"] or "") != str(run["writeback_receipt_id"] or ""):
            errors.append(RECEIPT_COHERENCE_ERROR)
        if str(heads["latest_run_id"] or "") != str(run["run_id"] or ""):
            errors.append("MSC-RC-RUNTIME-HEAD-001")
        if str(heads["local_date"] or "") != str(run["local_date"] or ""):
            errors.append("MSC-RC-DAY-ROLLOVER-001")
        expected_enabled_feature_count = len(
            (feature_registry_meta or {}).get(
                "enabled_feature_keys"
            )
            or []
        )
        if feature_count != expected_enabled_feature_count:
            errors.append("MSC-RC-FEATURE-OMISSION-001")
        if dashboard_count != len(DASHBOARD_SECTIONS):
            errors.append("MSC-RC-DASH-CONTRACT-015")

        expected_stages = {
            ("pre_analytic", stage) for stage in PRE_ANALYTIC_STAGES
        } | {
            ("boot_extension", stage)
            for stage in BOOT_EXTENSION_STAGES
        } | {
            ("analytic", stage) for stage in ANALYTIC_STAGES
        } | {
            ("persistence", stage) for stage in PERSISTENCE_STAGES
        } | {
            ("post_commit", stage) for stage in POST_COMMIT_STAGES
        }
        actual_stages = {(str(row["phase"]), str(row["stage"])) for row in stage_rows}
        if actual_stages != expected_stages:
            errors.append("MSC-RC-STAGE-OMISSION-001")
        if any(str(row["status"]) not in ALLOWED_STAGE_STATUSES for row in stage_rows):
            errors.append("MSC-RC-STAGE-STATUS-001")

        return {
            "ok": not errors,
            "schema": "MSC-RELATIONAL-RUNTIME-VERIFY-1.0",
            "relation_id": relation_id,
            "run_id": target_run,
            "errors": sorted(set(errors)),
            "checks": {
                "runtime_date": run["local_date"],
                "heads_date": heads["local_date"],
                "day_rollover_status": (
                    rollover.get("status") if rollover else None
                ),
                "fresh_observation_window": (
                    rollover.get("fresh_observation_window")
                    if rollover
                    else None
                ),
                "prior_formal_eod_status": (
                    prior_resolution.get("status")
                    if prior_resolution
                    else None
                ),
                "prior_formal_eod_close_date": (
                    prior_resolution.get("selected_close_date")
                    if prior_resolution
                    else None
                ),
                "daily_state_id": (
                    persisted_daily_state.get("daily_state_id")
                    if persisted_daily_state
                    else None
                ),
                "daily_state_status": (
                    persisted_daily_state.get("status")
                    if persisted_daily_state
                    else None
                ),
                "event_register_id": (
                    persisted_event_register.get("event_register_id")
                    if persisted_event_register
                    else None
                ),
                "event_register_status": (
                    persisted_event_register.get("status")
                    if persisted_event_register
                    else None
                ),
                "event_register_packet_cursor_sequence": (
                    persisted_event_register.get(
                        "packet_cursor_sequence"
                    )
                    if persisted_event_register
                    else None
                ),
                "event_register_processed_horizon_sequence": (
                    persisted_event_register.get(
                        "processed_horizon_sequence"
                    )
                    if persisted_event_register
                    else None
                ),
                "event_register_packet_count": (
                    len(persisted_event_register.get("packet_index") or [])
                    if persisted_event_register
                    else 0
                ),
                "boot_receipt_schema": (
                    boot_receipt_payload.get("schema")
                    if boot_receipt_payload
                    else None
                ),
                "boot_receipt_source_contract": (
                    boot_receipt_payload.get("source_contract")
                    if boot_receipt_payload
                    else None
                ),
                "boot_receipt_readback_verified": (
                    boot_receipt_verification_meta.get(
                        "receipt_readback_verified"
                    )
                    if boot_receipt_verification_meta
                    else None
                ),
                "boot_readback_schema": (
                    boot_state_readback_meta.get("schema")
                    if boot_state_readback_meta
                    else None
                ),
                "boot_readback_status": (
                    boot_state_readback_meta.get("status")
                    if boot_state_readback_meta
                    else None
                ),
                "analytics_boot_gate_schema": (
                    analytics_boot_gate_meta.get("schema")
                    if analytics_boot_gate_meta
                    else None
                ),
                "analytics_boot_gate_status": (
                    analytics_boot_gate_meta.get("status")
                    if analytics_boot_gate_meta
                    else None
                ),
                "analytics_boot_gate_allowed": (
                    analytics_boot_gate_meta.get(
                        "analytics_allowed"
                    )
                    if analytics_boot_gate_meta
                    else None
                ),
                "analytics_boot_gate_stage_ordinal": (
                    int(gate_stage["ordinal"])
                    if gate_stage is not None
                    else None
                ),
                "ordered_analytic_execution_schema": (
                    ordered_analytic_execution_meta.get("schema")
                    if ordered_analytic_execution_meta
                    else None
                ),
                "ordered_analytic_execution_status": (
                    ordered_analytic_execution_meta.get("status")
                    if ordered_analytic_execution_meta
                    else None
                ),
                "ordered_analytic_execution_completed_count": (
                    len(
                        ordered_analytic_execution_meta.get(
                            "completed_native_stages"
                        )
                        or []
                    )
                    if ordered_analytic_execution_meta
                    else 0
                ),
                "ordered_analytic_execution_plan_authority": (
                    ordered_analytic_execution_meta.get(
                        "execution_plan_is_order_authority"
                    )
                    if ordered_analytic_execution_meta
                    else None
                ),
                "persistence_prepare_schema": (
                    persistence_prepare_meta.get("schema")
                    if persistence_prepare_meta
                    else None
                ),
                "persistence_prepare_status": (
                    persistence_prepare_meta.get("status")
                    if persistence_prepare_meta
                    else None
                ),
                "persistence_prepare_id": (
                    persistence_prepare_meta.get("prepare_id")
                    if persistence_prepare_meta
                    else None
                ),
                "persistence_prepare_input_count": (
                    len(
                        persistence_prepare_meta.get(
                            "required_inputs"
                        )
                        or []
                    )
                    if persistence_prepare_meta
                    else 0
                ),
                "persistence_prepare_validation_status": (
                    persistence_prepare_meta.get(
                        "validation_status"
                    )
                    if persistence_prepare_meta
                    else None
                ),
                "persistence_prepare_commit_decision": (
                    persistence_prepare_meta.get(
                        "commit_decision"
                    )
                    if persistence_prepare_meta
                    else None
                ),
                "persistence_validation_schema": (
                    persistence_validation_meta.get("schema")
                    if persistence_validation_meta
                    else None
                ),
                "persistence_validation_status": (
                    persistence_validation_meta.get("status")
                    if persistence_validation_meta
                    else None
                ),
                "persistence_validation_failure_count": (
                    len(
                        persistence_validation_meta.get("failures")
                        or []
                    )
                    if persistence_validation_meta
                    else None
                ),
                "persistence_validation_staged_writes_applied": (
                    persistence_validation_meta.get(
                        "metadata", {}
                    ).get("staged_writes_applied")
                    if persistence_validation_meta
                    else None
                ),
                "persistence_transaction_schema": (
                    persistence_transaction_meta.get("schema")
                    if persistence_transaction_meta
                    else None
                ),
                "persistence_transaction_status": (
                    persistence_transaction_meta.get("status")
                    if persistence_transaction_meta
                    else None
                ),
                "persistence_transaction_decision": (
                    persistence_transaction_meta.get("decision")
                    if persistence_transaction_meta
                    else None
                ),
                "persistence_transaction_applied_count": (
                    len(
                        persistence_transaction_meta.get(
                            "applied_components"
                        )
                        or []
                    )
                    if persistence_transaction_meta
                    else 0
                ),
                "persistence_transaction_readback_verified": (
                    persistence_transaction_meta.get(
                        "readback_verified"
                    )
                    if persistence_transaction_meta
                    else None
                ),
                "persistence_readback_schema": (
                    persistence_readback_meta.get("schema")
                    if persistence_readback_meta
                    else None
                ),
                "persistence_readback_status": (
                    persistence_readback_meta.get("status")
                    if persistence_readback_meta
                    else None
                ),
                "persistence_readback_failure_count": (
                    len(
                        persistence_readback_meta.get("failures")
                        or []
                    )
                    if persistence_readback_meta
                    else None
                ),
                "persistence_readback_source_error_count": (
                    len(
                        persistence_readback_meta.get(
                            "source_errors"
                        )
                        or []
                    )
                    if persistence_readback_meta
                    else None
                ),
                "health_reconciliation_schema": (
                    health_reconciliation_meta.get("schema")
                    if health_reconciliation_meta
                    else None
                ),
                "health_reconciliation_status": (
                    health_reconciliation_meta.get("status")
                    if health_reconciliation_meta
                    else None
                ),
                "health_reconciliation_failure_count": (
                    len(
                        health_reconciliation_meta.get("failures")
                        or []
                    )
                    if health_reconciliation_meta
                    else None
                ),
                "health_no_verified_pending_contradiction": (
                    (
                        health_reconciliation_meta.get("checks")
                        or {}
                    ).get(
                        "no_verified_pending_contradiction"
                    )
                    if health_reconciliation_meta
                    else None
                ),
                "receipt_coherence_schema": (
                    receipt_coherence_meta.get("schema")
                    if receipt_coherence_meta
                    else None
                ),
                "receipt_coherence_status": (
                    receipt_coherence_meta.get("status")
                    if receipt_coherence_meta
                    else None
                ),
                "receipt_coherence_failure_count": (
                    len(
                        receipt_coherence_meta.get("failures") or []
                    )
                    if receipt_coherence_meta
                    else None
                ),
                "runtime_latest_verified_receipt_matches_writeback_latest_commit_receipt": (
                    (
                        receipt_coherence_meta.get(
                            "runtime_latest_verified_receipt"
                        )
                        == receipt_coherence_meta.get(
                            "writeback_latest_commit_receipt_id"
                        )
                    )
                    if receipt_coherence_meta
                    else None
                ),
                "persistence_journal_schema": (
                    persistence_journal_meta.get("schema")
                    if persistence_journal_meta
                    else None
                ),
                "persistence_journal_status": (
                    persistence_journal_meta.get("status")
                    if persistence_journal_meta
                    else None
                ),
                "persistence_journal_entry_count": (
                    persistence_journal_meta.get("entry_count")
                    if persistence_journal_meta
                    else None
                ),
                "persistence_journal_latest_sequence": (
                    persistence_journal_meta.get(
                        "latest_sequence"
                    )
                    if persistence_journal_meta
                    else None
                ),
                "persistence_retry_schema": (
                    persistence_transaction_meta.get(
                        "metadata", {}
                    ).get("retry_schema")
                    if persistence_transaction_meta
                    else None
                ),
                "persistence_idempotency_key_registered": (
                    idempotency_row is not None
                ),
                "persistence_idempotency_decision": (
                    str(idempotency_row["durable_decision"])
                    if idempotency_row is not None
                    else None
                ),
                "boot_manifest_schema": (
                    boot_manifest_meta.get("schema")
                    if boot_manifest_meta
                    else None
                ),
                "boot_manifest_source_schema": (
                    boot_manifest_meta.get("source_schema")
                    if boot_manifest_meta
                    else None
                ),
                "boot_manifest_sha256": (
                    boot_manifest_meta.get("manifest_sha256")
                    if boot_manifest_meta
                    else None
                ),
                "execution_plan_schema": (
                    execution_plan_meta.get("schema")
                    if execution_plan_meta
                    else None
                ),
                "execution_plan_source_schema": (
                    execution_plan_meta.get("source_schema")
                    if execution_plan_meta
                    else None
                ),
                "execution_plan_sha256": (
                    execution_plan_meta.get("plan_sha256")
                    if execution_plan_meta
                    else None
                ),
                "feature_registry_schema": (
                    feature_registry_meta.get("schema")
                    if feature_registry_meta
                    else None
                ),
                "feature_registry_source_schema": (
                    feature_registry_meta.get("source_schema")
                    if feature_registry_meta
                    else None
                ),
                "feature_registry_sha256": (
                    feature_registry_meta.get("registry_sha256")
                    if feature_registry_meta
                    else None
                ),
                "feature_registry_enabled_count": (
                    feature_registry_meta.get("enabled_feature_count")
                    if feature_registry_meta
                    else None
                ),
                "feature_dispatch_schema": (
                    feature_dispatch_meta.get("schema")
                    if feature_dispatch_meta
                    else None
                ),
                "feature_dispatch_status": (
                    feature_dispatch_meta.get("status")
                    if feature_dispatch_meta
                    else None
                ),
                "feature_dispatch_completed_count": (
                    feature_dispatch_meta.get(
                        "completed_feature_count"
                    )
                    if feature_dispatch_meta
                    else None
                ),
                "feature_dispatch_silent_omission": (
                    feature_dispatch_meta.get("silent_omission")
                    if feature_dispatch_meta
                    else None
                ),
                "no_data_status_schema": NO_DATA_STATUS_SCHEMA,
                "no_data_report_schema": (
                    no_data_report_meta.get("schema")
                    if no_data_report_meta
                    else None
                ),
                "no_data_feature_missing_count": (
                    no_data_report_meta.get("feature_missing_count")
                    if no_data_report_meta
                    else None
                ),
                "no_data_dashboard_missing_count": (
                    no_data_report_meta.get(
                        "dashboard_missing_count"
                    )
                    if no_data_report_meta
                    else None
                ),
                "no_data_silent_omission": False,
                "no_data_prose_only_substitution": False,
                "stale_runtime_head_self_heal_status": (
                    stale_head_heal_meta.get("status")
                    if stale_head_heal_meta
                    else None
                ),
                "stale_runtime_head_self_heal_performed": (
                    bool(stale_head_heal_meta.get("performed"))
                    if stale_head_heal_meta
                    else None
                ),
                "stale_runtime_head_self_heal_repair_id": (
                    stale_head_heal_meta.get("repair_id")
                    if stale_head_heal_meta
                    else None
                ),
                "artifact_resolver_schema": (
                    artifact_resolution_meta.get("schema")
                    if artifact_resolution_meta
                    else None
                ),
                "artifact_resolver_status": (
                    artifact_resolution_meta.get("status")
                    if artifact_resolution_meta
                    else None
                ),
                "artifact_selected_count": (
                    len(artifact_resolution_meta.get("selected") or {})
                    if artifact_resolution_meta
                    else None
                ),
                "artifact_rejected_count": (
                    len(artifact_resolution_meta.get("rejected") or [])
                    if artifact_resolution_meta
                    else None
                ),
                "canonical_heads_schema": (
                    canonical_heads_meta.get("schema")
                    if canonical_heads_meta
                    else None
                ),
                "canonical_heads_resolved_count": (
                    canonical_heads_meta.get("resolved_head_count")
                    if canonical_heads_meta
                    else None
                ),
                "canonical_heads_missing": (
                    canonical_heads_meta.get("missing_head_keys")
                    if canonical_heads_meta
                    else None
                ),
                "head_initial_assignment_count": (
                    len(
                        head_supersession_meta.get(
                            "initial_assignments"
                        )
                        or []
                    )
                    if head_supersession_meta
                    else None
                ),
                "head_supersession_count": (
                    len(
                        head_supersession_meta.get("supersessions") or []
                    )
                    if head_supersession_meta
                    else None
                ),
                "head_unchanged_count": (
                    len(
                        head_supersession_meta.get(
                            "unchanged_head_keys"
                        )
                        or []
                    )
                    if head_supersession_meta
                    else None
                ),
                "feature_count": feature_count,
                "expected_feature_count": (
                    expected_enabled_feature_count
                ),
                "dashboard_section_count": dashboard_count,
                "expected_dashboard_section_count": len(DASHBOARD_SECTIONS),
                "stage_count": len(actual_stages),
                "expected_stage_count": len(expected_stages),
                "boot_receipt_match": str(heads["latest_boot_receipt_id"] or "") == str(run["boot_receipt_id"] or ""),
                "next_day_boot_checkpoint_schema": (
                    next_day_checkpoint_meta.get("schema")
                    if next_day_checkpoint_meta
                    else None
                ),
                "next_day_boot_checkpoint_status": (
                    next_day_checkpoint_meta.get("status")
                    if next_day_checkpoint_meta
                    else None
                ),
                "next_day_boot_checkpoint_consumed_this_run": (
                    next_day_checkpoint_meta.get(
                        "checkpoint_consumed_this_run"
                    )
                    if next_day_checkpoint_meta
                    else None
                ),
                "next_day_boot_checkpoint_durable_status": (
                    str(next_day_checkpoint_row["status"])
                    if next_day_checkpoint_row is not None
                    else None
                ),
                "writeback_receipt_match": str(heads["latest_writeback_receipt_id"] or "") == str(run["writeback_receipt_id"] or ""),
            },
        }

    def cold_start(
        self,
        relation_id: str,
        *,
        local_date: str | None = None,
        mode: str = "cold_start",
        metadata: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        self.store.get_relation(relation_id)
        boot_manifest = self._load_boot_manifest()
        execution_plan = self._load_execution_plan(boot_manifest)
        local_date = local_date or datetime.date.today().isoformat()
        day_rollover = self._resolve_day_rollover(
            relation_id,
            str(local_date),
        )
        local_date = day_rollover["target_local_date"]
        run_id = "rel-run-" + uuid.uuid4().hex
        started = utcnow()
        artifact_resolution = self._resolve_runtime_artifacts(
            relation_id,
            local_date,
        )
        heads = self._latest_heads(
            relation_id,
            local_date,
            artifact_resolution=artifact_resolution,
        )
        daily_state = self._load_or_create_daily_state(
            relation_id,
            local_date,
            run_id=run_id,
            prior_formal_eod=heads.get("prior_formal_eod"),
        )
        day_rollover["current_day_status"] = daily_state["status"]
        source_horizon = int(
            ((heads.get("latest_event") or {}).get("ingest_sequence") or 0)
        )
        source_horizon_stamp = self._source_horizon_stamp(
            relation_id,
            source_horizon,
        )
        event_register = self._load_or_create_event_register(
            relation_id,
            local_date,
            run_id=run_id,
            source_horizon_sequence=source_horizon,
            day_status=daily_state["status"],
        )
        run_metadata = dict(metadata or {})
        run_metadata["boot_manifest"] = boot_manifest
        run_metadata["execution_plan"] = execution_plan
        run_metadata["source_horizon"] = source_horizon_stamp
        run_metadata["day_rollover"] = day_rollover
        run_metadata["daily_state"] = daily_state
        run_metadata["event_register"] = event_register
        run_metadata["artifact_resolution"] = artifact_resolution
        run_metadata["canonical_heads"] = heads["canonical_heads"]
        run_metadata["stale_runtime_head_self_heal"] = {
            "schema": STALE_HEAD_SELF_HEAL_SCHEMA,
            "owner": "CurrentHeadResolver",
            "status": "PENDING",
            "performed": False,
        }
        with self.store.connect() as c:
            c.execute(
                """
                INSERT INTO relational_runtime_runs(
                    run_id,relation_id,local_date,mode,status,
                    source_horizon_sequence,boot_receipt_id,
                    writeback_receipt_id,error_code,started_at,
                    completed_at,metadata_json
                ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)
                """,
                (
                    run_id,
                    relation_id,
                    local_date,
                    mode,
                    "RUNNING",
                    source_horizon,
                    None,
                    None,
                    None,
                    started,
                    None,
                    _json(run_metadata),
                ),
            )

        pre_results: list[StageResult] = []
        runtime_boot_state: dict[str, Any] | None = None
        boot_readback: dict[str, Any] | None = None
        boot_receipt: str | None = None
        boot_receipt_verification: dict[str, Any] | None = None
        for ordinal, stage in enumerate(PRE_ANALYTIC_STAGES, start=1):
            if stage == "LOAD_BOOT_MANIFEST":
                status = "PASS"
                detail = boot_manifest
            elif stage == "LOAD_EXECUTION_PLAN":
                status = "PASS"
                detail = execution_plan
            elif stage == "RESOLVE_LOCAL_DATE":
                status = "PASS"
                detail = day_rollover
            elif stage == "RUN_ARTIFACT_RESOLVER_ANTI_STALENESS_CHECK":
                status = artifact_resolution["status"]
                detail = artifact_resolution
            elif stage == "RESOLVE_PREVIOUS_FORMAL_EOD":
                prior_resolution = heads["prior_formal_eod_resolution"]
                status = (
                    "PASS"
                    if prior_resolution["status"] == "RESOLVED"
                    else "NO_OP"
                )
                detail = {
                    "resolution": prior_resolution,
                    "prior_formal_eod": heads["prior_formal_eod"],
                    "migration_day_checkpoint": heads.get(
                        "migration_day_checkpoint"
                    ),
                    "next_day_boot_checkpoint": heads.get(
                        "next_day_boot_checkpoint"
                    ),
                }
            elif stage == "PROMOTE_FORMAL_EOD_HEAD":
                formal_head = heads["canonical_heads"]["heads"][
                    "formal_eod"
                ]
                status = (
                    "PASS"
                    if formal_head["status"] == "RESOLVED"
                    else "NO_OP"
                )
                detail = formal_head
            elif stage == "SELF_HEAL_STALE_RUNTIME_HEAD":
                detail = self._self_heal_stale_runtime_head(
                    relation_id,
                    run_id,
                    heads["canonical_heads"],
                )
                status = (
                    "PASS"
                    if detail["status"] == "HEALED"
                    else (
                        "BLOCKED"
                        if detail["status"] == "BLOCKED"
                        else "NO_OP"
                    )
                )
                run_metadata["stale_runtime_head_self_heal"] = detail
                run_metadata["canonical_heads"] = heads[
                    "canonical_heads"
                ]
                with self.store.connect() as c:
                    c.execute(
                        """
                        UPDATE relational_runtime_runs
                        SET metadata_json=?
                        WHERE run_id=?
                        """,
                        (_json(run_metadata), run_id),
                    )
            elif stage == "CREATE_OR_LOAD_CURRENT_DAY_DAILY_STATE":
                status = "PASS"
                detail = daily_state
            elif stage == "CREATE_OR_LOAD_CURRENT_DAY_EVENT_REGISTER":
                status = "PASS"
                detail = event_register
            elif stage == "INITIALIZE_OR_RESOLVE_CURRENT_TIMELINE_HEAD":
                timeline_head = heads["canonical_heads"]["heads"][
                    "current_timeline"
                ]
                status = (
                    "PASS"
                    if timeline_head["status"] == "RESOLVED"
                    else "NO_OP"
                )
                detail = timeline_head
            elif stage == "INITIALIZE_OR_RESOLVE_CURRENT_LIVE_WALL_HEAD":
                live_head = heads["canonical_heads"]["heads"][
                    "current_live_wall"
                ]
                status = (
                    "PASS"
                    if live_head["status"] == "RESOLVED"
                    else "NO_OP"
                )
                detail = live_head
            elif stage == "RESOLVE_WEEKLY_GOALS_HEAD":
                weekly_head = heads["canonical_heads"]["heads"][
                    "weekly_goal"
                ]
                status = (
                    "PASS"
                    if weekly_head["status"] == "RESOLVED"
                    else "NO_OP"
                )
                detail = weekly_head
            elif stage == "RESOLVE_CALIBRATION_STATE_HEAD":
                calibration_head = heads["canonical_heads"]["heads"][
                    "calibration"
                ]
                status = (
                    "PASS"
                    if calibration_head["status"] == "RESOLVED"
                    else "NO_OP"
                )
                detail = calibration_head
            elif stage == "RESOLVE_MASTER_WALL_OVERLAY":
                overlay_head = heads["canonical_heads"]["heads"][
                    "master_wall_overlay"
                ]
                status = (
                    "PASS"
                    if overlay_head["status"] == "RESOLVED"
                    else "NO_OP"
                )
                detail = overlay_head
            elif stage == "WRITE_CURRENT_HEADS":
                self._track_head_supersessions(
                    relation_id,
                    run_id,
                    heads["canonical_heads"],
                )
                run_metadata["canonical_heads"] = heads[
                    "canonical_heads"
                ]
                with self.store.connect() as c:
                    c.execute(
                        """
                        UPDATE relational_runtime_runs
                        SET metadata_json=?
                        WHERE run_id=?
                        """,
                        (_json(run_metadata), run_id),
                    )
                status = "PASS"
                detail = heads["canonical_heads"]
            elif stage == "WRITE_RUNTIME_BOOT_STATE":
                persisted = self._persist_runtime_boot_state(
                    relation_id=relation_id,
                    local_date=local_date,
                    run_id=run_id,
                    source_horizon=source_horizon,
                    heads=heads,
                )
                runtime_boot_state = {
                    "schema": BOOT_RUNTIME_STATE_SCHEMA,
                    "owner": "BootGate",
                    "status": "PASS",
                    "relation_id": relation_id,
                    "run_id": run_id,
                    "local_date": local_date,
                    "runtime_head": persisted,
                    "current_heads_written": True,
                    "runtime_state_written": True,
                    "receipt_linked": False,
                    "analytics_started": False,
                }
                run_metadata["runtime_boot_state"] = (
                    runtime_boot_state
                )
                with self.store.connect() as c:
                    c.execute(
                        """
                        UPDATE relational_runtime_runs
                        SET metadata_json=?
                        WHERE run_id=?
                        """,
                        (_json(run_metadata), run_id),
                    )
                status = "PASS"
                detail = runtime_boot_state
            elif stage == "READBACK_VERIFY_BOOT_STATE":
                boot_readback = self._readback_boot_state(
                    relation_id=relation_id,
                    local_date=local_date,
                    run_id=run_id,
                    source_horizon=source_horizon,
                    heads=heads,
                    daily_state=daily_state,
                    event_register=event_register,
                )
                run_metadata["boot_state_readback"] = boot_readback
                with self.store.connect() as c:
                    c.execute(
                        """
                        UPDATE relational_runtime_runs
                        SET metadata_json=?
                        WHERE run_id=?
                        """,
                        (_json(run_metadata), run_id),
                    )
                status = boot_readback["status"]
                detail = boot_readback
            elif stage == "WRITE_BOOT_RECEIPT":
                if (
                    boot_readback is None
                    or boot_readback.get("status") != "PASS"
                    or runtime_boot_state is None
                ):
                    status = "BLOCKED"
                    detail = {
                        "schema": BOOT_SCHEMA,
                        "owner": "BootGate",
                        "status": "BLOCKED",
                        "source_contract": COLD_START_SOURCE_CONTRACT,
                        "error_code": "MSC-RC-BOOT-RECEIPT-001",
                        "reason": (
                            "durable boot-state readback did not pass"
                        ),
                        "receipt_written": False,
                        "analytics_started": False,
                    }
                else:
                    boot_receipt = (
                        "rel-boot-" + uuid.uuid4().hex
                    )
                    resolved_boot_state = {
                        "runtime_boot_state": runtime_boot_state,
                        "boot_state_readback": boot_readback,
                        "canonical_heads": heads[
                            "canonical_heads"
                        ],
                        "daily_state_id": daily_state[
                            "daily_state_id"
                        ],
                        "event_register_id": event_register[
                            "event_register_id"
                        ],
                        "source_horizon": source_horizon_stamp,
                    }
                    boot_payload = {
                        "schema": BOOT_SCHEMA,
                        "owner": "BootGate",
                        "status": "PASS",
                        "source_contract":
                            COLD_START_SOURCE_CONTRACT,
                        "receipt_id": boot_receipt,
                        "local_date": local_date,
                        "relation_id": relation_id,
                        "run_id": run_id,
                        "source_horizon_sequence": source_horizon,
                        "source_horizon": source_horizon_stamp,
                        "boot_manifest": boot_manifest,
                        "execution_plan": execution_plan,
                        "heads": heads,
                        "day_rollover": day_rollover,
                        "prior_formal_eod_resolution": heads[
                            "prior_formal_eod_resolution"
                        ],
                        "daily_state": daily_state,
                        "event_register": event_register,
                        "artifact_resolution": artifact_resolution,
                        "stale_runtime_head_self_heal":
                            run_metadata[
                                "stale_runtime_head_self_heal"
                            ],
                        "canonical_heads": heads[
                            "canonical_heads"
                        ],
                        "runtime_boot_state": runtime_boot_state,
                        "boot_state_readback": boot_readback,
                        "resolved_boot_state_sha256": (
                            hashlib.sha256(
                                _json(
                                    resolved_boot_state
                                ).encode("utf-8")
                            ).hexdigest()
                        ),
                        "source_hard_preflight_step_count": 8,
                        "native_pre_analytic_stage_count": len(
                            PRE_ANALYTIC_STAGES
                        ),
                        "pre_receipt_stage_count": len(
                            pre_results
                        ),
                        "analytics_forbidden_before_receipt": True,
                        "analytics_started_before_receipt": False,
                        "feature_registry_loaded_before_receipt":
                            False,
                        "receipt_readback_required": True,
                        "analytics_gate_enforced_by_receipt_writer":
                            False,
                        "ordered_analytic_execution_performed":
                            False,
                    }
                    self._write_receipt(
                        relation_id,
                        run_id,
                        "BOOT",
                        "PASS",
                        boot_payload,
                        receipt_id=boot_receipt,
                    )
                    durable_receipt = self._read_receipt(
                        receipt_id=boot_receipt,
                        relation_id=relation_id,
                        run_id=run_id,
                    )
                    receipt_readback_ok = bool(
                        durable_receipt is not None
                        and durable_receipt.get("receipt_kind")
                        == "BOOT"
                        and durable_receipt.get("status") == "PASS"
                        and durable_receipt.get("payload")
                        == boot_payload
                    )
                    if not receipt_readback_ok:
                        status = "BLOCKED"
                        detail = {
                            "schema": BOOT_SCHEMA,
                            "owner": "BootGate",
                            "status": "BLOCKED",
                            "source_contract":
                                COLD_START_SOURCE_CONTRACT,
                            "receipt_id": boot_receipt,
                            "error_code":
                                "MSC-RC-BOOT-RECEIPT-001",
                            "reason": (
                                "BOOT receipt durable readback failed"
                            ),
                            "receipt_written": True,
                            "receipt_readback_verified": False,
                            "analytics_started": False,
                        }
                    else:
                        checkpoint_consumption = (
                            self._consume_next_day_boot_checkpoint(
                                relation_id=relation_id,
                                local_date=local_date,
                                run_id=run_id,
                                boot_receipt_id=boot_receipt,
                                heads=heads,
                                daily_state=daily_state,
                                event_register=event_register,
                            )
                        )
                        boot_payload[
                            "next_day_boot_checkpoint_consumption"
                        ] = checkpoint_consumption
                        run_metadata[
                            "next_day_boot_checkpoint_consumption"
                        ] = checkpoint_consumption

                        if checkpoint_consumption.get(
                            "status"
                        ) == "BLOCKED":
                            with self.store.connect() as c:
                                c.execute(
                                    """
                                    UPDATE relational_runtime_receipts
                                    SET status='BLOCKED',
                                        payload_json=?
                                    WHERE receipt_id=? AND run_id=?
                                    """,
                                    (
                                        _json(boot_payload),
                                        boot_receipt,
                                        run_id,
                                    ),
                                )
                            status = "BLOCKED"
                            detail = {
                                "schema": BOOT_SCHEMA,
                                "owner": "BootGate",
                                "status": "BLOCKED",
                                "source_contract":
                                    COLD_START_SOURCE_CONTRACT,
                                "receipt_id": boot_receipt,
                                "error_code":
                                    NEXT_DAY_BOOT_CHECKPOINT_ERROR,
                                "reason": (
                                    "next-day boot checkpoint "
                                    "consumption failed"
                                ),
                                "receipt_written": True,
                                "receipt_readback_verified": True,
                                "next_day_boot_checkpoint":
                                    checkpoint_consumption,
                                "analytics_started": False,
                            }
                        else:
                            with self.store.connect() as c:
                                c.execute(
                                    """
                                    UPDATE relational_runtime_receipts
                                    SET payload_json=?
                                    WHERE receipt_id=? AND run_id=?
                                    """,
                                    (
                                        _json(boot_payload),
                                        boot_receipt,
                                        run_id,
                                    ),
                                )
                            linked_receipt = self._read_receipt(
                                receipt_id=boot_receipt,
                                relation_id=relation_id,
                                run_id=run_id,
                            )
                            linked_readback_ok = bool(
                                linked_receipt is not None
                                and linked_receipt.get(
                                    "receipt_kind"
                                ) == "BOOT"
                                and linked_receipt.get("status")
                                == "PASS"
                                and linked_receipt.get("payload")
                                == boot_payload
                            )
                            if not linked_readback_ok:
                                status = "BLOCKED"
                                detail = {
                                    "schema": BOOT_SCHEMA,
                                    "owner": "BootGate",
                                    "status": "BLOCKED",
                                    "source_contract":
                                        COLD_START_SOURCE_CONTRACT,
                                    "receipt_id": boot_receipt,
                                    "error_code":
                                        "MSC-RC-BOOT-RECEIPT-001",
                                    "reason": (
                                        "checkpoint-linked BOOT "
                                        "receipt readback failed"
                                    ),
                                    "receipt_written": True,
                                    "receipt_readback_verified":
                                        False,
                                    "analytics_started": False,
                                }
                            else:
                                boot_receipt_verification = {
                                    "schema": BOOT_SCHEMA,
                                    "owner": "BootGate",
                                    "status": "PASS",
                                    "source_contract":
                                        COLD_START_SOURCE_CONTRACT,
                                    "receipt_id": boot_receipt,
                                    "receipt_written": True,
                                    "receipt_readback_verified":
                                        True,
                                    "resolved_boot_state_sha256":
                                        boot_payload[
                                            "resolved_boot_state_sha256"
                                        ],
                                    "next_day_boot_checkpoint":
                                        checkpoint_consumption,
                                    "analytics_started": False,
                                    "analytics_gate_enforced":
                                        False,
                                }
                                run_metadata[
                                    "boot_receipt_verification"
                                ] = boot_receipt_verification
                                with self.store.connect() as c:
                                    c.execute(
                                        """
                                        UPDATE relational_runtime_heads
                                        SET latest_boot_receipt_id=?,
                                            status='BOOT_VERIFIED',
                                            updated_at=?
                                        WHERE relation_id=?
                                        """,
                                        (
                                            boot_receipt,
                                            utcnow(),
                                            relation_id,
                                        ),
                                    )
                                    c.execute(
                                        """
                                        UPDATE relational_runtime_runs
                                        SET boot_receipt_id=?,
                                            metadata_json=?
                                        WHERE run_id=?
                                        """,
                                        (
                                            boot_receipt,
                                            _json(run_metadata),
                                            run_id,
                                        ),
                                    )
                                status = "PASS"
                                detail = (
                                    boot_receipt_verification
                                )
            else:
                status = "PASS"
                detail = {}
            pre_results.append(
                self._record_stage(
                    run_id,
                    "pre_analytic",
                    ordinal,
                    stage,
                    status,
                    detail,
                )
            )
            if status == "BLOCKED" and stage in {
                "RUN_ARTIFACT_RESOLVER_ANTI_STALENESS_CHECK",
                "SELF_HEAL_STALE_RUNTIME_HEAD",
                "READBACK_VERIFY_BOOT_STATE",
                "WRITE_BOOT_RECEIPT",
            }:
                if (
                    stage
                    == "RUN_ARTIFACT_RESOLVER_ANTI_STALENESS_CHECK"
                ):
                    error_code = "MSC-RC-ARTIFACT-STALE-001"
                elif stage == "SELF_HEAL_STALE_RUNTIME_HEAD":
                    error_code = "MSC-RC-STALE-RUNTIME-HEAD-001"
                elif (
                    stage == "WRITE_BOOT_RECEIPT"
                    and isinstance(detail, dict)
                    and detail.get("error_code")
                    == NEXT_DAY_BOOT_CHECKPOINT_ERROR
                ):
                    error_code = NEXT_DAY_BOOT_CHECKPOINT_ERROR
                else:
                    error_code = "MSC-RC-BOOT-RECEIPT-001"
                with self.store.connect() as c:
                    c.execute(
                        """
                        UPDATE relational_runtime_runs
                        SET status='FAIL',error_code=?,completed_at=?
                        WHERE run_id=?
                        """,
                        (
                            error_code,
                            utcnow(),
                            run_id,
                        ),
                    )
                    if error_code in {
                        "MSC-RC-BOOT-RECEIPT-001",
                        NEXT_DAY_BOOT_CHECKPOINT_ERROR,
                    }:
                        c.execute(
                            """
                            UPDATE relational_runtime_heads
                            SET status=?,updated_at=?
                            WHERE relation_id=? AND latest_run_id=?
                            """,
                            (
                                (
                                    "NEXT_DAY_CHECKPOINT_BLOCKED"
                                    if error_code
                                    == NEXT_DAY_BOOT_CHECKPOINT_ERROR
                                    else "BOOT_RECEIPT_BLOCKED"
                                ),
                                utcnow(),
                                relation_id,
                                run_id,
                            ),
                        )
                raise RuntimeError(
                    error_code + ": pre-analytic boot reconciliation blocked"
                )

        if (
            boot_receipt is None
            or boot_receipt_verification is None
        ):
            raise RuntimeError(
                "MSC-RC-BOOT-RECEIPT-001: pre-analytic BOOT receipt "
                "was not durably verified"
            )

        boot_extension_results: list[StageResult] = []
        analytics_boot_gate = self._evaluate_analytics_boot_gate(
            relation_id=relation_id,
            run_id=run_id,
            boot_receipt_id=boot_receipt,
            execution_plan=execution_plan,
            boot_receipt_verification=boot_receipt_verification,
        )
        run_metadata["analytics_boot_gate"] = analytics_boot_gate
        with self.store.connect() as c:
            c.execute(
                """
                UPDATE relational_runtime_runs
                SET metadata_json=?
                WHERE run_id=?
                """,
                (_json(run_metadata), run_id),
            )
        boot_extension_results.append(
            self._record_stage(
                run_id,
                "boot_extension",
                1,
                "ENFORCE_ANALYTICS_BOOT_GATE",
                analytics_boot_gate["status"],
                analytics_boot_gate,
            )
        )
        if analytics_boot_gate["status"] != "PASS":
            with self.store.connect() as c:
                c.execute(
                    """
                    UPDATE relational_runtime_runs
                    SET status='FAIL',error_code=?,completed_at=?
                    WHERE run_id=?
                    """,
                    (
                        ANALYTICS_BOOT_GATE_ERROR,
                        utcnow(),
                        run_id,
                    ),
                )
                c.execute(
                    """
                    UPDATE relational_runtime_heads
                    SET status='ANALYTICS_BOOT_GATE_BLOCKED',
                        updated_at=?
                    WHERE relation_id=? AND latest_run_id=?
                    """,
                    (utcnow(), relation_id, run_id),
                )
            raise RuntimeError(
                ANALYTICS_BOOT_GATE_ERROR
                + ": BOOT receipt did not authorize analytics"
            )
        with self.store.connect() as c:
            c.execute(
                """
                UPDATE relational_runtime_heads
                SET status='ANALYTICS_GATE_PASS',updated_at=?
                WHERE relation_id=? AND latest_run_id=?
                """,
                (utcnow(), relation_id, run_id),
            )

        try:
            feature_registry = self._load_feature_registry(
                boot_manifest
            )
        except RuntimeError as exc:
            detail = {
                "schema": FEATURE_REGISTRY_SCHEMA,
                "owner": "FeatureRuntimeManager",
                "status": "BLOCKED",
                "error_code": "MSC-RC-FEATURE-REGISTRY-001",
                "boot_receipt_id": boot_receipt,
                "reason": str(exc),
                "analytics_started": False,
                "features_dispatched": False,
            }
            boot_extension_results.append(
                self._record_stage(
                    run_id,
                    "boot_extension",
                    2,
                    "LOAD_FEATURE_REGISTRY",
                    "BLOCKED",
                    detail,
                )
            )
            with self.store.connect() as c:
                c.execute(
                    """
                    UPDATE relational_runtime_runs
                    SET status='FAIL',error_code=?,completed_at=?
                    WHERE run_id=?
                    """,
                    (
                        "MSC-RC-FEATURE-REGISTRY-001",
                        utcnow(),
                        run_id,
                    ),
                )
                c.execute(
                    """
                    UPDATE relational_runtime_heads
                    SET status='FEATURE_REGISTRY_BLOCKED',updated_at=?
                    WHERE relation_id=?
                    """,
                    (utcnow(), relation_id),
                )
            raise

        run_metadata["feature_registry"] = feature_registry
        with self.store.connect() as c:
            c.execute(
                """
                UPDATE relational_runtime_runs
                SET metadata_json=?
                WHERE run_id=?
                """,
                (_json(run_metadata), run_id),
            )
        boot_extension_results.append(
            self._record_stage(
                run_id,
                "boot_extension",
                2,
                "LOAD_FEATURE_REGISTRY",
                "PASS",
                feature_registry,
            )
        )

        ordered_analytic_execution, ordered_analytic_pairs = (
            self._prepare_ordered_analytic_execution(
                relation_id=relation_id,
                run_id=run_id,
                execution_plan=execution_plan,
                analytics_boot_gate=analytics_boot_gate,
                feature_registry=feature_registry,
            )
        )
        run_metadata["ordered_analytic_execution"] = (
            ordered_analytic_execution
        )
        with self.store.connect() as c:
            c.execute(
                """
                UPDATE relational_runtime_runs
                SET metadata_json=?
                WHERE run_id=?
                """,
                (_json(run_metadata), run_id),
            )
        if ordered_analytic_execution["status"] != "READY":
            with self.store.connect() as c:
                c.execute(
                    """
                    UPDATE relational_runtime_runs
                    SET status='FAIL',error_code=?,completed_at=?
                    WHERE run_id=?
                    """,
                    (
                        ORDERED_ANALYTIC_EXECUTION_ERROR,
                        utcnow(),
                        run_id,
                    ),
                )
                c.execute(
                    """
                    UPDATE relational_runtime_heads
                    SET status='ANALYTIC_ORDER_BLOCKED',
                        updated_at=?
                    WHERE relation_id=? AND latest_run_id=?
                    """,
                    (utcnow(), relation_id, run_id),
                )
            raise RuntimeError(
                ORDERED_ANALYTIC_EXECUTION_ERROR
                + ": execution-plan analytic order is not runnable"
            )
        ordered_analytic_execution["status"] = "RUNNING"
        run_metadata["ordered_analytic_execution"] = (
            ordered_analytic_execution
        )
        with self.store.connect() as c:
            c.execute(
                """
                UPDATE relational_runtime_runs
                SET metadata_json=?
                WHERE run_id=?
                """,
                (_json(run_metadata), run_id),
            )

        # Analytics are permitted only after the durable BOOT receipt has
        # passed the execution-plan gate, the feature registry has loaded,
        # and the Orchestrator has activated the plan-defined stage order.
        relation_state = self.store.state(relation_id, limit=500)
        historian_state = (
            self.historian.query_patterns(
                relation_id,
                limit=500,
                runtime_eligible_only=True,
            )
            if self.historian is not None
            else None
        )
        growth_state = (
            self.growth.state(relation_id, limit=500)
            if self.growth is not None
            else None
        )
        generated_growth = None
        selected_growth = None
        feature_results: dict[str, Any] = {}
        feature_dispatch: dict[str, Any] | None = None
        analytic_results: list[StageResult] = []
        for ordinal, (
            source_stage,
            stage,
        ) in enumerate(ordered_analytic_pairs, start=1):
            if stage == "INGEST_NEW_OR_DIRTY_SOURCE":
                status = "NO_OP"
                detail = {
                    "reason": "source ingestion is owned by MSC Ingest; runtime consumes committed events",
                    "source_horizon_sequence": source_horizon,
                    "source_horizon": source_horizon_stamp,
                }
            elif stage == "BUILD_ACTOR_RUNTIME":
                status = "PARTIAL"
                detail = {
                    "reason": "actor telemetry is persisted separately from counterpart relational state",
                    "counterpart_state_mutation": False,
                }
            elif stage == "BUILD_COUNTERPART_OBSERVABLE_CONTEXT":
                status = "PASS" if historian_state is not None else "PARTIAL"
                detail = {
                    "historian": (
                        (historian_state or {}).get("summary")
                        if historian_state is not None
                        else None
                    ),
                    "hidden_state_oracle": False,
                    "historical_prior_is_current_fact": False,
                    "historical_or_nonlive_migration_evidence_excluded": True,
                }
            elif stage == "BUILD_SHARED_INTERFACE":
                status = "PASS"
                detail = {
                    "shared_source_ancestry_capped": bool(
                        (historian_state or {}).get("independence", {}).get(
                            "shared_ancestry_does_not_multiply_weight"
                        )
                    ),
                    "dashboard_creates_evidence": False,
                }
            elif stage == "RUN_ACTION_SENSORS":
                count = int((relation_state.get("summary") or {}).get("actions") or 0)
                status = "PASS" if count else "NO_OP"
                detail = {"action_count": count}
            elif stage == "RUN_WALL_SENSORS":
                count = int((relation_state.get("summary") or {}).get("snapshots") or 0)
                status = "PASS" if count else "NO_OP"
                detail = {"snapshot_count": count}
            elif stage == "RUN_BOUNDARY_GATES":
                count = int((relation_state.get("summary") or {}).get("gates") or 0)
                status = "PASS"
                detail = {"active_gate_count": count}
            elif stage == "RUN_TEMPORAL_TRAJECTORY":
                model = self.temporal_model(relation_id)
                status = model["status"] if model["status"] in ALLOWED_STAGE_STATUSES else "PARTIAL"
                detail = model
            elif stage == "RUN_SENSOR_WALL_COCALIBRATION":
                status = "NO_OP"
                detail = {"reason": "numeric movement requires explicit calibration decision"}
            elif stage == "DISPATCH_ENABLED_FEATURES":
                feature_results, feature_dispatch = (
                    self._dispatch_enabled_features(
                        run_id=run_id,
                        feature_registry=feature_registry,
                        relation_state=relation_state,
                        heads=heads,
                        source_horizon_stamp=source_horizon_stamp,
                    )
                )
                status = feature_dispatch["status"]
                detail = feature_dispatch
                run_metadata["feature_dispatch"] = feature_dispatch
                run_metadata["feature_registry"] = feature_registry
                with self.store.connect() as c:
                    c.execute(
                        """
                        UPDATE relational_runtime_runs
                        SET metadata_json=?
                        WHERE run_id=?
                        """,
                        (_json(run_metadata), run_id),
                    )
            elif stage == "RUN_SIRIUS_SUSTAINABILITY":
                status = "PASS" if growth_state is not None else "PARTIAL"
                detail = {
                    "relationship_probing_forbidden": True,
                    "independent_actor_benefit_required": True,
                    "automatic_execution": False,
                    "growth_summary": (
                        (growth_state or {}).get("summary")
                        if growth_state is not None
                        else None
                    ),
                }
            elif stage == "GENERATE_GROWTH_CANDIDATES":
                if self.growth is None:
                    status = "PARTIAL"
                    detail = {"reason": "growth engine unavailable"}
                else:
                    generated_growth = self.growth.generate_from_opportunities(
                        relation_id,
                        actor="relational-runtime",
                    )
                    generated_count = len(generated_growth.get("generated") or [])
                    skipped_count = len(generated_growth.get("skipped") or [])
                    status = (
                        "PASS"
                        if generated_count and not skipped_count
                        else "PARTIAL"
                        if generated_count or skipped_count
                        else "NO_OP"
                    )
                    detail = {
                        "generated": generated_count,
                        "skipped": skipped_count,
                        "invented_scores": False,
                    }
            elif stage == "SCORE_AND_SELECT_OBJECTIVE":
                if self.growth is None:
                    status = "PARTIAL"
                    detail = {"reason": "growth engine unavailable"}
                else:
                    candidate_ids = [
                        item["candidate_id"]
                        for item in (generated_growth or {}).get("generated", [])
                        if item.get("candidate_id")
                    ]
                    selected_growth = self.growth.compete(
                        relation_id,
                        candidate_ids=candidate_ids or None,
                        actor="relational-runtime",
                    )
                    status = "PASS" if selected_growth.get("selected") else "NO_OP"
                    detail = {
                        "selected_candidate_id": (
                            (selected_growth.get("selected") or {}).get("candidate_id")
                        ),
                        "owner_review_required": bool(
                            selected_growth.get("owner_review_required")
                        ),
                        "automatic_execution": False,
                    }
            elif stage == "RENDER_CANONICAL_DASHBOARD":
                status = "PASS"
                detail = {"presentation_only": True, "domain_parity_verified": False}
            elif stage == "RENDER_MORNING_OPERATING_BRIEF":
                # CAP-215: a scheduled step is not a generated, source-verified
                # morning brief or a successful writeback. Surface the gap.
                status = "PARTIAL"
                detail = {
                    "presentation_only": True,
                    "report_generated": False,
                    "source_morning_run_verified": False,
                    "domain_parity_verified": False,
                    "owner_gates_unchanged": True,
                    "required_read_only_projection": "GET /api/relational/dashboard/canonical",
                }
            else:
                status = "PASS"
                detail = {}
            analytic_results.append(
                self._record_stage(
                    run_id,
                    "analytic",
                    ordinal,
                    stage,
                    status,
                    detail,
                )
            )
            ordered_analytic_execution[
                "completed_source_stages"
            ].append(source_stage)
            ordered_analytic_execution[
                "completed_native_stages"
            ].append(stage)
            ordered_analytic_execution["stage_statuses"][
                source_stage
            ] = {
                "ordinal": ordinal,
                "source_stage": source_stage,
                "native_stage": stage,
                "status": status,
            }
            ordered_analytic_execution[
                "last_completed_ordinal"
            ] = ordinal

            if status in {"BLOCKED", "FAIL"}:
                ordered_analytic_execution["status"] = "BLOCKED"
                ordered_analytic_execution["error_code"] = (
                    "MSC-RC-FEATURE-DISPATCH-001"
                    if stage == "DISPATCH_ENABLED_FEATURES"
                    else ORDERED_ANALYTIC_EXECUTION_ERROR
                )
                ordered_analytic_execution[
                    "failed_source_stage"
                ] = source_stage
                ordered_analytic_execution[
                    "failed_native_stage"
                ] = stage
                run_metadata["ordered_analytic_execution"] = (
                    ordered_analytic_execution
                )
                with self.store.connect() as c:
                    c.execute(
                        """
                        UPDATE relational_runtime_runs
                        SET metadata_json=?,status='FAIL',
                            error_code=?,completed_at=?
                        WHERE run_id=?
                        """,
                        (
                            _json(run_metadata),
                            ordered_analytic_execution["error_code"],
                            utcnow(),
                            run_id,
                        ),
                    )
                    c.execute(
                        """
                        UPDATE relational_runtime_heads
                        SET status=?,updated_at=?
                        WHERE relation_id=? AND latest_run_id=?
                        """,
                        (
                            "FEATURE_DISPATCH_BLOCKED"
                            if stage == "DISPATCH_ENABLED_FEATURES"
                            else "ANALYTIC_ORDER_BLOCKED",
                            utcnow(),
                            relation_id,
                            run_id,
                        ),
                    )
                raise RuntimeError(
                    ordered_analytic_execution["error_code"]
                    + ": ordered analytic execution blocked at "
                    + source_stage
                )

            run_metadata["ordered_analytic_execution"] = (
                ordered_analytic_execution
            )
            with self.store.connect() as c:
                c.execute(
                    """
                    UPDATE relational_runtime_runs
                    SET metadata_json=?
                    WHERE run_id=?
                    """,
                    (_json(run_metadata), run_id),
                )

        ordered_analytic_execution["status"] = "PASS"
        ordered_analytic_execution["error_code"] = None
        ordered_analytic_execution["all_stages_executed"] = (
            ordered_analytic_execution["completed_source_stages"]
            == ordered_analytic_execution["source_analytic_sequence"]
            and ordered_analytic_execution["completed_native_stages"]
            == ordered_analytic_execution["native_analytic_sequence"]
        )
        ordered_analytic_execution["ordered_execution_complete"] = (
            ordered_analytic_execution["all_stages_executed"]
            and ordered_analytic_execution["last_completed_ordinal"]
            == ordered_analytic_execution["expected_stage_count"]
        )
        if not ordered_analytic_execution["ordered_execution_complete"]:
            ordered_analytic_execution["status"] = "BLOCKED"
            ordered_analytic_execution["error_code"] = (
                ORDERED_ANALYTIC_EXECUTION_ERROR
            )
            run_metadata["ordered_analytic_execution"] = (
                ordered_analytic_execution
            )
            with self.store.connect() as c:
                c.execute(
                    """
                    UPDATE relational_runtime_runs
                    SET metadata_json=?,status='FAIL',
                        error_code=?,completed_at=?
                    WHERE run_id=?
                    """,
                    (
                        _json(run_metadata),
                        ORDERED_ANALYTIC_EXECUTION_ERROR,
                        utcnow(),
                        run_id,
                    ),
                )
                c.execute(
                    """
                    UPDATE relational_runtime_heads
                    SET status='ANALYTIC_ORDER_BLOCKED',
                        updated_at=?
                    WHERE relation_id=? AND latest_run_id=?
                    """,
                    (utcnow(), relation_id, run_id),
                )
            raise RuntimeError(
                ORDERED_ANALYTIC_EXECUTION_ERROR
                + ": analytic sequence did not complete in plan order"
            )
        run_metadata["ordered_analytic_execution"] = (
            ordered_analytic_execution
        )
        with self.store.connect() as c:
            c.execute(
                """
                UPDATE relational_runtime_runs
                SET metadata_json=?
                WHERE run_id=?
                """,
                (_json(run_metadata), run_id),
            )

        dashboard = {}
        with self.store.connect() as c:
            for section in DASHBOARD_SECTIONS:
                if section == "PRE_ANALYTIC_BOOT_RECEIPT":
                    status, payload = "PASS", {"receipt_id": boot_receipt}
                elif section == "DAY_ROLLOVER_STATUS":
                    status, payload = "PASS", day_rollover
                elif section == "CURRENT_HEADS":
                    status, payload = "PASS", heads
                elif section == "RELATIONSHIP_WALL":
                    status = "PASS" if heads["latest_snapshot"] else "UNKNOWN"
                    payload = {"latest_snapshot": heads["latest_snapshot"]}
                elif section == "BOUNDARY_AND_GATES":
                    status, payload = "PASS", {
                        "active_gates": relation_state.get("active_gates") or []
                    }
                elif section in {
                    value["dashboard_section"]
                    for value in feature_results.values()
                }:
                    attached = [
                        {"feature": key, **value}
                        for key, value in feature_results.items()
                        if value["dashboard_section"] == section
                    ]
                    attached_statuses = {
                        str(item.get("status") or "")
                        for item in attached
                    }
                    if "PASS" in attached_statuses:
                        status = "PASS"
                    elif "PARTIAL" in attached_statuses:
                        status = "PARTIAL"
                    elif "UNKNOWN" in attached_statuses:
                        status = "UNKNOWN"
                    elif (
                        attached_statuses
                        and attached_statuses == {"NOT_APPLICABLE"}
                    ):
                        status = "NOT_APPLICABLE"
                    else:
                        status = "NO_OP"
                    payload = {"features": attached}
                elif section == "FINAL_RUN_RECEIPT":
                    status, payload = "UNKNOWN", {
                        "reason": "written after post-commit verification"
                    }
                else:
                    status, payload = "PARTIAL", {
                        "reason": (
                            "required dashboard section has no complete "
                            "native value in the current runtime surface"
                        )
                    }
                payload = (
                    dict(payload)
                    if isinstance(payload, dict)
                    else {"value": payload}
                )
                payload["missing_data_status"] = (
                    self._dashboard_status_semantics(
                        section=section,
                        status=status,
                        payload=payload,
                    )
                )
                payload["source_horizon"] = source_horizon_stamp
                c.execute(
                    """
                    INSERT OR REPLACE INTO relational_dashboard_audit(
                        run_id,section_key,status,payload_json,created_at
                    ) VALUES(?,?,?,?,?)
                    """,
                    (run_id, section, status, _json(payload), utcnow()),
                )
                dashboard[section] = {"status": status, "payload": payload}

        no_data_report = self._no_data_report(
            feature_results=feature_results,
            dashboard=dashboard,
        )
        run_metadata["no_data_status_emission"] = no_data_report
        run_metadata["feature_dispatch"] = feature_dispatch
        with self.store.connect() as c:
            c.execute(
                """
                UPDATE relational_runtime_runs
                SET metadata_json=?
                WHERE run_id=?
                """,
                (_json(run_metadata), run_id),
            )

        try:
            persistence_prepare = (
                self._prepare_persistence_transaction(
                    relation_id=relation_id,
                    run_id=run_id,
                    local_date=local_date,
                    source_horizon=source_horizon,
                    source_horizon_stamp=source_horizon_stamp,
                    event_register=event_register,
                    heads=heads,
                    daily_state=daily_state,
                    feature_results=feature_results,
                    dashboard=dashboard,
                    no_data_report=no_data_report,
                    ordered_analytic_execution=
                        ordered_analytic_execution,
                )
            )
        except RuntimeError as exc:
            detail = {
                "schema": PERSISTENCE_PREPARE_SCHEMA,
                "owner": "RuntimePersistenceManager",
                "status": "BLOCKED",
                "error_code": PERSISTENCE_PREPARE_ERROR,
                "reason": str(exc),
                "validation_status": "NOT_RUN",
                "commit_decision": "UNDECIDED",
                "commit_applied": False,
                "readback_verified": False,
            }
            self._record_stage(
                run_id,
                "persistence",
                1,
                "PREPARE",
                "BLOCKED",
                detail,
            )
            with self.store.connect() as c:
                c.execute(
                    """
                    UPDATE relational_runtime_runs
                    SET status='FAIL',error_code=?,completed_at=?
                    WHERE run_id=?
                    """,
                    (
                        PERSISTENCE_PREPARE_ERROR,
                        utcnow(),
                        run_id,
                    ),
                )
                c.execute(
                    """
                    UPDATE relational_runtime_heads
                    SET status='PERSISTENCE_PREPARE_BLOCKED',
                        updated_at=?
                    WHERE relation_id=? AND latest_run_id=?
                    """,
                    (utcnow(), relation_id, run_id),
                )
            raise

        ordered_analytic_execution[
            "transactional_prepare_started"
        ] = True
        run_metadata["ordered_analytic_execution"] = (
            ordered_analytic_execution
        )
        run_metadata["persistence_prepare"] = persistence_prepare
        with self.store.connect() as c:
            c.execute(
                """
                UPDATE relational_runtime_runs
                SET metadata_json=?
                WHERE run_id=?
                """,
                (_json(run_metadata), run_id),
            )
        persistence_results: list[StageResult] = [
            self._record_stage(
                run_id,
                "persistence",
                1,
                "PREPARE",
                "PASS",
                persistence_prepare,
            )
        ]

        persistence_prepare, persistence_validation = (
            self._validate_persistence_prepare(
                persistence_prepare=persistence_prepare,
                feature_registry=feature_registry,
            )
        )
        run_metadata["persistence_prepare"] = persistence_prepare
        run_metadata["persistence_validation"] = (
            persistence_validation
        )
        with self.store.connect() as c:
            c.execute(
                """
                UPDATE relational_runtime_runs
                SET metadata_json=?
                WHERE run_id=?
                """,
                (_json(run_metadata), run_id),
            )
        persistence_results.append(
            self._record_stage(
                run_id,
                "persistence",
                2,
                "VALIDATE_DATES_HORIZONS_FEATURE_OUTPUTS",
                (
                    "PASS"
                    if persistence_validation["status"] == "PASS"
                    else "BLOCKED"
                ),
                persistence_validation,
            )
        )
        if persistence_validation["status"] != "PASS":
            with self.store.connect() as c:
                c.execute(
                    """
                    UPDATE relational_runtime_runs
                    SET status='FAIL',error_code=?,completed_at=?
                    WHERE run_id=?
                    """,
                    (
                        PERSISTENCE_VALIDATION_ERROR,
                        utcnow(),
                        run_id,
                    ),
                )
                c.execute(
                    """
                    UPDATE relational_runtime_heads
                    SET status='PERSISTENCE_VALIDATION_BLOCKED',
                        updated_at=?
                    WHERE relation_id=? AND latest_run_id=?
                    """,
                    (utcnow(), relation_id, run_id),
                )
            failures = list(
                persistence_validation.get("failures") or []
            )
            failure_detail = ",".join(
                str(item) for item in failures
            )
            raise RuntimeError(
                PERSISTENCE_VALIDATION_ERROR
                + ": prepared transaction failed commit invariants"
                + (
                    ": " + failure_detail
                    if failure_detail
                    else ""
                )
            )

        (
            persistence_prepare,
            persistence_validation,
            persistence_transaction,
        ) = self._commit_or_abort_persistence_transaction(
            persistence_prepare=persistence_prepare,
            persistence_validation=persistence_validation,
        )
        run_metadata["persistence_prepare"] = persistence_prepare
        run_metadata["persistence_validation"] = (
            persistence_validation
        )
        run_metadata["persistence_transaction"] = (
            persistence_transaction
        )
        with self.store.connect() as c:
            c.execute(
                """
                UPDATE relational_runtime_runs
                SET metadata_json=?
                WHERE run_id=?
                """,
                (_json(run_metadata), run_id),
            )
        persistence_results.append(
            self._record_stage(
                run_id,
                "persistence",
                3,
                "COMMIT_OR_ABORT",
                (
                    "PASS"
                    if persistence_transaction["decision"]
                    == "COMMIT"
                    else "BLOCKED"
                ),
                persistence_transaction,
            )
        )
        if persistence_transaction["decision"] != "COMMIT":
            with self.store.connect() as c:
                c.execute(
                    """
                    UPDATE relational_runtime_runs
                    SET status='FAIL',error_code=?,completed_at=?
                    WHERE run_id=?
                    """,
                    (
                        PERSISTENCE_TRANSACTION_ERROR,
                        utcnow(),
                        run_id,
                    ),
                )
                c.execute(
                    """
                    UPDATE relational_runtime_heads
                    SET status='PERSISTENCE_ABORTED',updated_at=?
                    WHERE relation_id=? AND latest_run_id=?
                    """,
                    (utcnow(), relation_id, run_id),
                )
            raise RuntimeError(
                PERSISTENCE_TRANSACTION_ERROR
                + ": atomic persistence transaction aborted"
            )

        post_results: list[StageResult] = []
        persistence_readback: dict[str, Any] | None = None
        health_reconciliation: dict[str, Any] | None = None
        for ordinal, stage in enumerate(POST_COMMIT_STAGES, start=1):
            if stage == "COMMIT_TEMPORAL_LEARNING":
                model = self.temporal_model(relation_id)
                status, detail = (
                    ("PASS" if model.get("n", 0) else "NO_OP"),
                    model,
                )
            elif stage == "READBACK_VERIFY_ALL":
                (
                    persistence_prepare,
                    persistence_validation,
                    persistence_transaction,
                    persistence_readback,
                ) = self._verify_persistence_readback(
                    persistence_prepare=persistence_prepare,
                    persistence_validation=persistence_validation,
                    persistence_transaction=persistence_transaction,
                )
                run_metadata["persistence_prepare"] = (
                    persistence_prepare
                )
                run_metadata["persistence_validation"] = (
                    persistence_validation
                )
                run_metadata["persistence_transaction"] = (
                    persistence_transaction
                )
                run_metadata["persistence_readback"] = (
                    persistence_readback
                )
                with self.store.connect() as c:
                    c.execute(
                        """
                        UPDATE relational_runtime_runs
                        SET metadata_json=?
                        WHERE run_id=?
                        """,
                        (_json(run_metadata), run_id),
                    )
                status = (
                    "PASS"
                    if persistence_readback["status"] == "PASS"
                    else "BLOCKED"
                )
                detail = persistence_readback
            elif stage == "RECONCILE_HEALTH":
                if persistence_readback is None:
                    raise RuntimeError(
                        HEALTH_RECONCILIATION_ERROR
                        + ": health reconciliation requires verified readback"
                    )
                health_reconciliation = (
                    self._reconcile_post_commit_health(
                        persistence_readback=persistence_readback,
                        persistence_transaction=persistence_transaction,
                    )
                )
                run_metadata["health_reconciliation"] = (
                    health_reconciliation
                )
                with self.store.connect() as c:
                    c.execute(
                        """
                        UPDATE relational_runtime_runs
                        SET metadata_json=?
                        WHERE run_id=?
                        """,
                        (_json(run_metadata), run_id),
                    )
                status = (
                    "PASS"
                    if health_reconciliation["status"] == "PASS"
                    else "BLOCKED"
                )
                detail = health_reconciliation
            elif stage == "WRITE_FINAL_RUN_RECEIPT":
                status, detail = "PASS", {"pending_receipt_write": True}
            else:
                status, detail = "PASS", {}
            post_results.append(
                self._record_stage(run_id, "post_commit", ordinal, stage, status, detail)
            )
            if (
                stage == "READBACK_VERIFY_ALL"
                and persistence_readback is not None
                and persistence_readback["status"] != "PASS"
            ):
                with self.store.connect() as c:
                    c.execute(
                        """
                        UPDATE relational_runtime_runs
                        SET status='FAIL',error_code=?,completed_at=?
                        WHERE run_id=?
                        """,
                        (
                            PERSISTENCE_READBACK_ERROR,
                            utcnow(),
                            run_id,
                        ),
                    )
                raise RuntimeError(
                    PERSISTENCE_READBACK_ERROR
                    + ": committed persistence readback diverged"
                )
            if (
                stage == "RECONCILE_HEALTH"
                and health_reconciliation is not None
                and health_reconciliation["status"] != "PASS"
            ):
                with self.store.connect() as c:
                    c.execute(
                        """
                        UPDATE relational_runtime_runs
                        SET status='FAIL',error_code=?,completed_at=?
                        WHERE run_id=?
                        """,
                        (
                            HEALTH_RECONCILIATION_ERROR,
                            utcnow(),
                            run_id,
                        ),
                    )
                raise RuntimeError(
                    HEALTH_RECONCILIATION_ERROR
                    + ": verified persistence conflicts with health state"
                )

        receipt_payload = {
            "schema": WRITEBACK_SCHEMA,
            "relation_id": relation_id,
            "run_id": run_id,
            "local_date": local_date,
            "boot_receipt_id": boot_receipt,
            "source_horizon_sequence": source_horizon,
            "source_horizon": source_horizon_stamp,
            "boot_manifest": boot_manifest,
            "execution_plan": execution_plan,
            "analytics_boot_gate": analytics_boot_gate,
            "ordered_analytic_execution": ordered_analytic_execution,
            "persistence_prepare": persistence_prepare,
            "persistence_validation": persistence_validation,
            "persistence_transaction": persistence_transaction,
            "persistence_readback": persistence_readback,
            "health_reconciliation": health_reconciliation,
            "feature_registry": feature_registry,
            "feature_dispatch": feature_dispatch,
            "no_data_status_emission": no_data_report,
            "day_rollover": day_rollover,
            "prior_formal_eod_resolution": heads[
                "prior_formal_eod_resolution"
            ],
            "daily_state": daily_state,
            "artifact_resolution": artifact_resolution,
            "stale_runtime_head_self_heal": run_metadata[
                "stale_runtime_head_self_heal"
            ],
            "canonical_heads": heads["canonical_heads"],
            "feature_count": len(feature_results),
            "dashboard_section_count": len(dashboard),
            "all_features_emitted": (
                set(feature_results)
                == set(feature_registry["enabled_feature_keys"])
            ),
            "all_dashboard_sections_audited": set(dashboard) == set(DASHBOARD_SECTIONS),
        }
        final_receipt = "rel-writeback-" + uuid.uuid4().hex
        self._write_receipt(
            relation_id,
            run_id,
            "WRITEBACK",
            "PENDING_COHERENCE",
            receipt_payload,
            receipt_id=final_receipt,
        )
        with self.store.connect() as c:
            c.execute(
                """
                UPDATE relational_runtime_heads
                SET latest_writeback_receipt_id=?,
                    status='RECEIPT_COHERENCE_PENDING',
                    updated_at=?
                WHERE relation_id=? AND latest_run_id=?
                """,
                (final_receipt, utcnow(), relation_id, run_id),
            )
            c.execute(
                """
                UPDATE relational_runtime_runs
                SET writeback_receipt_id=?
                WHERE run_id=? AND relation_id=?
                """,
                (final_receipt, run_id, relation_id),
            )

        receipt_coherence = self._reconcile_receipt_coherence(
            relation_id=relation_id,
            run_id=run_id,
            receipt_id=final_receipt,
            expected_payload=receipt_payload,
        )
        run_metadata["receipt_coherence"] = receipt_coherence
        receipt_payload["receipt_coherence"] = receipt_coherence
        with self.store.connect() as c:
            c.execute(
                """
                UPDATE relational_runtime_runs
                SET metadata_json=?
                WHERE run_id=? AND relation_id=?
                """,
                (_json(run_metadata), run_id, relation_id),
            )
            c.execute(
                """
                UPDATE relational_runtime_receipts
                SET status=?,payload_json=?
                WHERE receipt_id=? AND relation_id=? AND run_id=?
                """,
                (
                    (
                        "PASS"
                        if receipt_coherence["status"] == "PASS"
                        else "BLOCKED"
                    ),
                    _json(receipt_payload),
                    final_receipt,
                    relation_id,
                    run_id,
                ),
            )
            c.execute(
                """
                UPDATE relational_stage_results
                SET status=?,detail_json=?,created_at=?
                WHERE run_id=? AND phase='post_commit'
                  AND stage='WRITE_FINAL_RUN_RECEIPT'
                """,
                (
                    (
                        "PASS"
                        if receipt_coherence["status"] == "PASS"
                        else "BLOCKED"
                    ),
                    _json(receipt_coherence),
                    utcnow(),
                    run_id,
                ),
            )
        if receipt_coherence["status"] != "PASS":
            with self.store.connect() as c:
                c.execute(
                    """
                    UPDATE relational_runtime_runs
                    SET status='FAIL',error_code=?,completed_at=?
                    WHERE run_id=? AND relation_id=?
                    """,
                    (
                        RECEIPT_COHERENCE_ERROR,
                        utcnow(),
                        run_id,
                        relation_id,
                    ),
                )
                c.execute(
                    """
                    UPDATE relational_runtime_heads
                    SET status='RECEIPT_COHERENCE_BLOCKED',
                        updated_at=?
                    WHERE relation_id=? AND latest_run_id=?
                    """,
                    (utcnow(), relation_id, run_id),
                )
            raise RuntimeError(
                RECEIPT_COHERENCE_ERROR
                + ": runtime and writeback receipt pointers disagree"
            )

        try:
            persistence_journal = self._append_persistence_journal(
                relation_id=relation_id,
                run_id=run_id,
                local_date=local_date,
                receipt_id=final_receipt,
                boot_receipt_id=boot_receipt,
                source_horizon_sequence=source_horizon,
                source_horizon=source_horizon_stamp,
                persistence_transaction=persistence_transaction,
                persistence_readback=persistence_readback,
                health_reconciliation=health_reconciliation,
                receipt_coherence=receipt_coherence,
            )
        except Exception as exc:
            with self.store.connect() as c:
                c.execute(
                    """
                    UPDATE relational_runtime_runs
                    SET status='FAIL',error_code=?,completed_at=?
                    WHERE run_id=? AND relation_id=?
                    """,
                    (
                        PERSISTENCE_JOURNAL_ERROR,
                        utcnow(),
                        run_id,
                        relation_id,
                    ),
                )
                c.execute(
                    """
                    UPDATE relational_runtime_heads
                    SET status='PERSISTENCE_JOURNAL_BLOCKED',
                        updated_at=?
                    WHERE relation_id=? AND latest_run_id=?
                    """,
                    (utcnow(), relation_id, run_id),
                )
            raise RuntimeError(
                PERSISTENCE_JOURNAL_ERROR
                + ": persistence journal append failed: "
                + str(exc)
            ) from exc
        run_metadata["persistence_journal"] = persistence_journal
        with self.store.connect() as c:
            c.execute(
                """
                UPDATE relational_runtime_runs
                SET metadata_json=?
                WHERE run_id=? AND relation_id=?
                """,
                (_json(run_metadata), run_id, relation_id),
            )

        dashboard["FINAL_RUN_RECEIPT"] = {
            "status": "PASS",
            "payload": {
                "receipt_id": final_receipt,
                "source_horizon": source_horizon_stamp,
                "missing_data_status": self._no_data_status(
                    status="PASS",
                    required_value="writeback_receipt_id",
                    available=True,
                    reason="final writeback receipt is durable",
                    scope="dashboard",
                ),
            },
        }
        with self.store.connect() as c:
            c.execute(
                """
                UPDATE relational_dashboard_audit
                SET status='PASS',payload_json=?,created_at=?
                WHERE run_id=? AND section_key='FINAL_RUN_RECEIPT'
                """,
                (
                    _json({
                        "receipt_id": final_receipt,
                        "source_horizon": source_horizon_stamp,
                        "missing_data_status": self._no_data_status(
                            status="PASS",
                            required_value="writeback_receipt_id",
                            available=True,
                            reason="final writeback receipt is durable",
                            scope="dashboard",
                        ),
                    }),
                    utcnow(),
                    run_id,
                ),
            )
            c.execute(
                """
                UPDATE relational_runtime_heads
                SET latest_writeback_receipt_id=?,status='PASS_VERIFIED_READBACK',
                    updated_at=? WHERE relation_id=?
                """,
                (final_receipt, utcnow(), relation_id),
            )
            c.execute(
                """
                UPDATE relational_runtime_runs
                SET status='PASS',writeback_receipt_id=?,completed_at=?
                WHERE run_id=?
                """,
                (final_receipt, utcnow(), run_id),
            )

            heads_row = c.execute(
                """
                SELECT latest_boot_receipt_id,latest_writeback_receipt_id,latest_run_id
                FROM relational_runtime_heads WHERE relation_id=?
                """,
                (relation_id,),
            ).fetchone()
            run_row = c.execute(
                """
                SELECT boot_receipt_id,writeback_receipt_id,status
                FROM relational_runtime_runs WHERE run_id=?
                """,
                (run_id,),
            ).fetchone()
        verification = self.verify_consistency(relation_id, run_id=run_id)
        if not verification["ok"]:
            with self.store.connect() as c:
                c.execute(
                    """
                    UPDATE relational_runtime_runs
                    SET status='FAIL',error_code=?
                    WHERE run_id=?
                    """,
                    (verification["errors"][0], run_id),
                )
            raise RuntimeError(
                "relational runtime consistency failure: "
                + ",".join(verification["errors"])
            )

        result = self.run_state(run_id)
        result["verification"] = verification
        return result

    def run_state(self, run_id: str) -> dict[str, Any]:
        with self.store.connect() as c:
            run = c.execute(
                "SELECT * FROM relational_runtime_runs WHERE run_id=?",
                (run_id,),
            ).fetchone()
            if run is None:
                raise KeyError(run_id)
            stages = c.execute(
                """
                SELECT * FROM relational_stage_results
                WHERE run_id=? ORDER BY
                    CASE phase
                      WHEN 'pre_analytic' THEN 1
                      WHEN 'boot_extension' THEN 2
                      WHEN 'analytic' THEN 3
                      WHEN 'persistence' THEN 4
                      WHEN 'post_commit' THEN 5
                      ELSE 6
                    END,
                    ordinal
                """,
                (run_id,),
            ).fetchall()
            features = c.execute(
                """
                SELECT * FROM relational_feature_results
                WHERE run_id=? ORDER BY feature_key
                """,
                (run_id,),
            ).fetchall()
            dashboard = c.execute(
                """
                SELECT * FROM relational_dashboard_audit
                WHERE run_id=? ORDER BY section_key
                """,
                (run_id,),
            ).fetchall()
            receipts = c.execute(
                """
                SELECT * FROM relational_runtime_receipts
                WHERE run_id=? ORDER BY created_at
                """,
                (run_id,),
            ).fetchall()
        run_item = dict(run)
        run_item["metadata"] = _decode(run_item.pop("metadata_json"), {})
        return {
            "ok": run_item["status"] == "PASS",
            "schema": SCHEMA,
            "run": run_item,
            "source_horizon": (
                run_item.get("metadata", {}).get("source_horizon")
            ),
            "stages": [
                {**dict(row), "detail": _decode(row["detail_json"], {})}
                for row in stages
            ],
            "features": [
                {**dict(row), "output": _decode(row["output_json"], {})}
                for row in features
            ],
            "dashboard_audit": [
                {**dict(row), "payload": _decode(row["payload_json"], {})}
                for row in dashboard
            ],
            "receipts": [
                {**dict(row), "payload": _decode(row["payload_json"], {})}
                for row in receipts
            ],
            "contracts": {
                "analytics_before_boot_receipt_forbidden": True,
                "preanalytic_boot_receipt_owned_by_later_transaction": False,
                "boot_runtime_state_written_before_readback": True,
                "boot_state_readback_required_before_receipt": True,
                "boot_receipt_is_durably_readback_verified": True,
                "boot_receipt_source_contract_v1_1_preserved": True,
                "boot_receipt_feature_registry_loads_after_receipt": True,
                "boot_receipt_is_gate_evidence_not_gate_enforcement": True,
                "analytics_boot_gate_owned_by_later_transaction": False,
                "analytics_boot_gate_schema": ANALYTICS_BOOT_GATE_SCHEMA,
                "analytics_boot_gate_reads_durable_boot_receipt": True,
                "analytics_boot_gate_uses_execution_plan_hard_gate": True,
                "analytics_boot_gate_runs_before_feature_registry": True,
                "analytics_boot_gate_runs_before_analytics": True,
                "analytics_boot_gate_fail_closed": True,
                "analytics_boot_gate_ordered_execution_owned_by_later_transaction": False,
                "ordered_analytic_execution_schema": ORDERED_ANALYTIC_EXECUTION_SCHEMA,
                "ordered_analytic_execution_plan_is_order_authority": True,
                "ordered_analytic_execution_uses_source_to_native_aliases": True,
                "ordered_analytic_execution_requires_gate_pass": True,
                "ordered_analytic_execution_requires_runtime_state": True,
                "ordered_analytic_execution_checkpoints_each_stage": True,
                "ordered_analytic_execution_fail_closed": True,
                "ordered_analytic_execution_postcommit_owned_by_later_transaction": True,
                "transactional_prepare_owned_by_later_transaction": False,
                "transactional_prepare_schema": PERSISTENCE_PREPARE_SCHEMA,
                "transactional_prepare_required_input_count": len(
                    PERSISTENCE_PREPARE_REQUIRED_INPUTS
                ),
                "transactional_prepare_component_hashes_required": True,
                "transactional_prepare_is_unvalidated": False,
                "transactional_prepare_commit_decision_is_undecided": False,
                "transactional_prepare_does_not_apply_commit": True,
                "transactional_prepare_readback_not_yet_performed": False,
                "transactional_prepare_commit_invariant_validation_owned_by_later_transaction": False,
                "persistence_validation_schema": PERSISTENCE_VALIDATION_SCHEMA,
                "persistence_validation_checks_dates": True,
                "persistence_validation_checks_horizons": True,
                "persistence_validation_checks_schemas": True,
                "persistence_validation_checks_features": True,
                "persistence_validation_source_writeback_error": PERSISTENCE_SOURCE_WRITEBACK_MISMATCH,
                "persistence_validation_does_not_apply_staged_writes": True,
                "persistence_validation_health_reconciliation_owned_by_transaction_61": True,
                "persistence_validation_receipt_coherence_owned_by_transaction_62": False,
                "transactional_prepare_atomic_commit_abort_owned_by_later_transaction": False,
                "persistence_transaction_schema": PERSISTENCE_TRANSACTION_SCHEMA,
                "persistence_transaction_sole_commit_authority": True,
                "persistence_transaction_applies_exact_prepared_component_set": True,
                "persistence_transaction_raw_evidence_immutable": True,
                "persistence_transaction_savepoint_atomicity": True,
                "persistence_transaction_abort_rolls_back_component_state": True,
                "persistence_transaction_event_register_cursor_committed": True,
                "persistence_transaction_runtime_horizon_committed": True,
                "persistence_transaction_post_commit_readback_owned_by_transaction_60": False,
                "persistence_readback_schema": PERSISTENCE_READBACK_SCHEMA,
                "persistence_readback_all_committed_state_reread": True,
                "persistence_readback_fail_closed": True,
                "persistence_readback_health_reconciliation_owned_by_transaction_61": False,
                "persistence_transaction_health_reconciliation_owned_by_transaction_61": False,
                "health_reconciliation_schema": HEALTH_RECONCILIATION_SCHEMA,
                "health_reconciliation_owner": "HealthReconciler",
                "health_reconciliation_verified_status": "PASS_VERIFIED_READBACK",
                "health_reconciliation_pending_live_status": "PENDING_LIVE_VALIDATION",
                "health_reconciliation_forbids_verified_pending_contradiction": True,
                "health_reconciliation_error": HEALTH_RECONCILIATION_ERROR,
                "persistence_transaction_receipt_coherence_owned_by_transaction_62": False,
                "receipt_coherence_schema": RECEIPT_COHERENCE_SCHEMA,
                "receipt_coherence_owner": "ReceiptReconciler",
                "receipt_coherence_error": RECEIPT_COHERENCE_ERROR,
                "receipt_coherence_source_invariant_enforced": True,
                "receipt_coherence_final_receipt_durable_before_check": True,
                "receipt_coherence_fail_closed": True,
                "receipt_coherence_persistence_journal_owned_by_transaction_63": False,
                "persistence_transaction_full_journal_owned_by_transaction_63": False,
                "persistence_journal_schema": PERSISTENCE_JOURNAL_SCHEMA,
                "persistence_journal_owner": "Journal",
                "persistence_journal_append_only": True,
                "persistence_journal_commit_receipt_recorded": True,
                "persistence_journal_readback_verification_recorded": True,
                "persistence_journal_hash_chain_required": True,
                "persistence_journal_source_error": PERSISTENCE_JOURNAL_SOURCE_ERROR,
                "persistence_journal_fail_closed_before_run_pass": True,
                "persistence_journal_retry_owned_by_transaction_64": False,
                "persistence_retry_schema": PERSISTENCE_RETRY_SCHEMA,
                "persistence_retry_owner": "Recovery",
                "persistence_retry_uses_idempotency_key": True,
                "persistence_retry_reads_journal": True,
                "persistence_retry_replays_durable_decision": True,
                "persistence_retry_never_reapplies_transaction": True,
                "persistence_retry_never_adds_journal_records": True,
                "persistence_retry_duplicate_request_returns_same_result": True,
                "persistence_retry_crash_recovery_owned_by_transaction_65": False,
                "persistence_recovery_schema": PERSISTENCE_RECOVERY_SCHEMA,
                "persistence_recovery_owner": "RecoveryCoordinator",
                "persistence_recovery_reads_durable_decision": True,
                "persistence_recovery_resumes_post_commit_participants": True,
                "persistence_recovery_never_reapplies_transaction": True,
                "persistence_recovery_abort_never_applies_participants": True,
                "persistence_recovery_verifies_completed_commit": True,
                "persistence_recovery_formal_eod_owned_by_transaction_66": False,
                "formal_eod_freeze_schema": "MSC-RELATIONAL-FORMAL-EOD-FREEZE-1.0",
                "formal_eod_freeze_owner": "FormalClose",
                "formal_eod_freeze_immutable": True,
                "formal_eod_freeze_late_evidence_addendum_only": True,
                "formal_eod_freeze_silent_rewrite_allowed": False,
                "formal_eod_freeze_next_day_checkpoint_owned_by_transaction_67": False,
                "next_day_boot_checkpoint_schema": NEXT_DAY_BOOT_CHECKPOINT_SCHEMA,
                "next_day_boot_checkpoint_owner": "CheckpointBuilder",
                "next_day_boot_checkpoint_ready_after_formal_close": True,
                "next_day_boot_checkpoint_consumed_before_analytics": True,
                "next_day_boot_checkpoint_consumed_status": "CONSUMED_PASS",
                "next_day_boot_checkpoint_prior_formal_eod_verified": True,
                "next_day_boot_checkpoint_open_branches_carried": True,
                "next_day_boot_checkpoint_prior_observations_not_copied": True,
                "next_day_boot_checkpoint_late_noncontact_not_invented": True,
                "next_day_boot_checkpoint_late_evidence_addendum_owned_by_transaction_68": True,
                "formal_eod_freeze_late_evidence_addendum_owned_by_transaction_68": True,
                "persistence_transaction_retry_owned_by_transaction_64": False,
                "transactional_prepare_legacy_postcommit_outside_manager_until_later_transaction": True,
                "legacy_postcommit_mutation_authority": False,
                "silent_feature_omission_forbidden": True,
                "silent_dashboard_omission_forbidden": True,
                "writeback_readback_required": True,
                "receipt_coherence_required": True,
                "analysis_outputs_source_horizon_stamped": True,
                "local_day_monotonicity_required": True,
                "prior_day_evidence_backfill_forbidden": True,
                "unresolved_branches_preserved_across_rollover": True,
                "daily_state_store_owned_by_later_transaction": False,
                "event_register_store_owned_by_later_transaction": False,
                "event_register_one_per_relation_local_day": True,
                "event_register_prior_day_packets_not_copied": True,
                "event_register_processed_horizon_not_advanced_on_load": True,
                "event_register_closed_day_not_reopened": True,
                "canonical_head_resolution_complete_before_analytics": True,
                "missing_canonical_heads_are_explicit": True,
                "head_supersession_tracking_owned_by_later_transaction": False,
                "head_supersession_history_append_only": True,
                "head_initial_assignment_is_not_supersession": True,
                "head_same_id_reboot_does_not_duplicate_history": True,
                "head_no_head_result_does_not_erase_prior_lineage": True,
                "artifact_anti_staleness_owned_by_later_transaction": False,
                "artifact_resolver_uses_explicit_version_markers": True,
                "artifact_resolver_filesystem_mtime_is_not_authority": True,
                "artifact_resolver_rejects_incompatible_newer_versions": True,
                "artifact_resolver_never_falls_back_to_stale_required_artifact": True,
                "artifact_resolver_does_not_rewrite_runtime_pointers": True,
                "stale_runtime_head_self_heal_owned_by_later_transaction": False,
                "stale_runtime_head_self_heal_formal_eod_only": True,
                "stale_runtime_head_self_heal_requires_validated_frozen_formal": True,
                "stale_runtime_head_self_heal_refuses_downgrade": True,
                "stale_runtime_head_self_heal_is_readback_verified": True,
                "boot_manifest_loading_owned_by_later_transaction": False,
                "boot_manifest_is_file_backed": True,
                "boot_manifest_hash_stamped": True,
                "boot_manifest_execution_plan_reference_only": True,
                "boot_manifest_feature_registry_reference_only": True,
                "boot_manifest_loader_does_not_execute_plan": True,
                "boot_manifest_loader_does_not_dispatch_features": True,
                "execution_plan_loading_owned_by_later_transaction": False,
                "execution_plan_is_file_backed": True,
                "execution_plan_source_hash_locked": True,
                "execution_plan_template_date_not_runtime_date": True,
                "execution_plan_loader_validates_native_compatibility": True,
                "execution_plan_loader_does_not_enforce_analytics_gate": True,
                "execution_plan_loader_does_not_execute_analytic_order": True,
                "execution_plan_loader_does_not_load_feature_registry": True,
                "execution_plan_loader_does_not_dispatch_features": True,
                "feature_registry_loading_owned_by_later_transaction": False,
                "feature_registry_is_file_backed": True,
                "feature_registry_source_hash_locked": True,
                "feature_registry_loads_after_boot_receipt": True,
                "feature_registry_loads_before_analytic_sequence": True,
                "feature_registry_native_compatibility_validated": True,
                "feature_registry_policy_preserved": True,
                "feature_registry_dispatch_authority_owned_by_later_transaction": False,
                "loaded_feature_registry_is_dispatch_authority": True,
                "enabled_feature_dispatch_occurs_at_declared_analytic_stage": True,
                "enabled_feature_dispatch_persists_exact_enabled_set": True,
                "enabled_feature_dispatch_static_registry_not_authority": True,
                "enabled_feature_dispatch_missing_data_policy_owned_by_later_transaction": False,
                "explicit_no_data_status_emission_owned_by_later_transaction": False,
                "explicit_no_data_status_schema": NO_DATA_STATUS_SCHEMA,
                "explicit_no_data_report_schema": NO_DATA_REPORT_SCHEMA,
                "explicit_no_data_allowed_statuses": list(
                    NO_DATA_ALLOWED_STATUSES
                ),
                "explicit_no_data_silent_omission_forbidden": True,
                "explicit_no_data_prose_only_substitution_forbidden": True,
                "explicit_no_data_final_receipt_is_lifecycle_deferred": True,
                "feature_registry_loader_does_not_dispatch_features": True,
                "feature_registry_loader_does_not_emit_missing_data_statuses": True,
                "prior_formal_eod_must_precede_local_day": True,
                "prior_formal_eod_is_frozen_reference": True,
                "late_evidence_cannot_rewrite_prior_formal_eod": True,
                "daily_state_one_per_relation_local_day": True,
                "daily_state_load_does_not_reopen_closed_day": True,
                "daily_state_prior_observations_not_copied": True,
                "daily_state_baseline_lineage_frozen_at_creation": True,
            },
        }
