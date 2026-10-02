"""Historian / Pattern Engine for MSC Relational Calibration.

The Historian queries persisted source-grounded episodes. It does not create
new evidence and it does not infer hidden state. Independence, controls,
contradictions, regime match, coverage, and sampling concentration are explicit.
"""
from __future__ import annotations

import datetime
import hashlib
import json
import math
import uuid
from collections import Counter, defaultdict
from typing import Any

from services.relational.msc_relational_calibration_store import RelationalCalibrationStore, now


CONTROL_ROLES = {
    "case",
    "negative_control",
    "contradictory",
    "neutral_control",
    "unknown",
}

LATE_EVIDENCE_ADDENDUM_SCHEMA = "MSC-RELATIONAL-LATE-EVIDENCE-ADDENDUM-1.0"
LATE_EVIDENCE_ADDENDUM_ERROR = "MSC-RC-LATE-EVIDENCE-ADDENDUM-001"
CALENDAR_ALIGNMENT_SCHEMA = "MSC-RELATIONAL-CALENDAR-ALIGNMENT-1.0"
CALENDAR_ALIGNMENT_ERROR = "MSC-RC-CALENDAR-ALIGNMENT-001"
GAP_CALCULATION_SCHEMA = "MSC-RELATIONAL-GAP-CALCULATION-1.0"
GAP_CALCULATION_ERROR = "MSC-RC-GAP-CALCULATION-001"
GAP_VELOCITY_SCHEMA = "MSC-RELATIONAL-GAP-VELOCITY-1.0"
GAP_VELOCITY_ERROR = "MSC-RC-GAP-VELOCITY-001"
MORPHOLOGY_COMPARISON_SCHEMA = "MSC-RELATIONAL-MORPHOLOGY-COMPARISON-1.0"
MORPHOLOGY_COMPARISON_ERROR = "MSC-RC-MORPHOLOGY-COMPARISON-001"
NEGATIVE_CONTROL_SEARCH_SCHEMA = "MSC-RELATIONAL-NEGATIVE-CONTROL-SEARCH-1.0"
NEGATIVE_CONTROL_SEARCH_ERROR = "MSC-RC-NEGATIVE-CONTROL-SEARCH-001"
CONTRADICTORY_EXAMPLE_SEARCH_SCHEMA = "MSC-RELATIONAL-CONTRADICTORY-EXAMPLE-SEARCH-1.0"
CONTRADICTORY_EXAMPLE_SEARCH_ERROR = "MSC-RC-CONTRADICTORY-EXAMPLE-001"
REGIME_ANALOGUE_SEARCH_SCHEMA = "MSC-RELATIONAL-REGIME-ANALOGUE-SEARCH-1.0"
REGIME_ANALOGUE_SEARCH_ERROR = "MSC-RC-REGIME-ANALOGUE-001"
OUTCOME_BLIND_RECONSTRUCTION_SCHEMA = "MSC-RELATIONAL-OUTCOME-BLIND-HISTORICAL-RECONSTRUCTION-1.0"
OUTCOME_BLIND_RECONSTRUCTION_ERROR = "MSC-RC-OUTCOME-BLIND-HISTORY-001"
SOURCE_BOUNDED_HISTORY_SCHEMA = "MSC-RELATIONAL-SOURCE-BOUNDED-HISTORY-1.0"
SOURCE_BOUNDED_HISTORY_ERROR = "MSC-RC-SOURCE-BOUNDED-HISTORY-001"
HISTORICAL_LIVE_LANE_SCHEMA = "MSC-RELATIONAL-HISTORICAL-LIVE-LANE-ISOLATION-1.0"
HISTORICAL_LIVE_LANE_ERROR = "MSC-RC-HISTORICAL-LIVE-LANE-001"
LATE_HISTORY_RECONSTRUCTION_SCHEMA = "MSC-RELATIONAL-LATE-HISTORY-RECONSTRUCTION-1.0"
LATE_HISTORY_RECONSTRUCTION_ERROR = "MSC-RC-LATE-HISTORY-RECONSTRUCTION-001"
SAMPLING_BIAS_ASSESSMENT_SCHEMA = "MSC-RELATIONAL-SAMPLING-BIAS-ASSESSMENT-1.0"
SAMPLING_BIAS_ASSESSMENT_ERROR = "MSC-RC-SAMPLING-BIAS-001"
MODE_BOUNDARY_SCHEMA = "MSC-HISTORIAN-MODE-BOUNDARY-1.0"
MODE_BOUNDARY_ERROR = "MSC-RC-HISTORIAN-MODE-BOUNDARY-001"
GROWTH_TRACKER_SOURCE_GUARD_SCHEMA = "MSC-HISTORIAN-GROWTH-TRACKER-SOURCE-GUARD-1.0"
GROWTH_TRACKER_SOURCE_GUARD_ERROR = "MSC-RC-GROWTH-TRACKER-SOURCE-GUARD-001"
GROWTH_TRACKER_SOURCE_INVENTORY_CUTOFF = "2026-09-30"
HISTORICAL_RECONSTRUCTION_CURSOR_SCHEMA = "MSC-HISTORIAN-RECONSTRUCTION-CURSOR-1.0"
HISTORICAL_RECONSTRUCTION_CURSOR_ERROR = "MSC-RC-HISTORIAN-RECONSTRUCTION-CURSOR-001"
HISTORICAL_RECONSTRUCTION_CURSOR_SOURCE_CUTOFF = "2026-09-30"
HISTORICAL_RECONSTRUCTION_CURSOR_SOURCES = [
    {
        "source_id": "historical-reconstruction-current-head-json",
        "source_ref": "Historical Reconstruction Current Head.json",
        "source_role": "pointer",
        "source_state": "STALE_POINTER",
        "precedence": 10,
        "complete_through": "2025-10-18 EOD",
        "visible_through": "2025-10-19 ~14:52",
        "completeness": "PARTIAL",
        "next_ingest": "2025-10-19 continuation",
    },
    {
        "source_id": "historical-reconstruction-partial-oct20",
        "source_ref": (
            "Thor-Els Historical Reconstruction through "
            "2025-10-20 PARTIAL.md"
        ),
        "source_role": "reconstruction",
        "source_state": "SUPERSEDED_CURSOR",
        "precedence": 20,
        "complete_through": "2025-10-19 EOD",
        "visible_through": "2025-10-20 ~17:02",
        "completeness": "PARTIAL",
        "next_ingest": "2025-10-20 continuation",
    },
    {
        "source_id": "historical-reconstruction-current-oct20",
        "source_ref": "Thor-Els Historical Reconstruction CURRENT.md",
        "source_role": "reconstruction",
        "source_state": "CURRENT_PRIMARY",
        "precedence": 30,
        "complete_through": (
            "2025-10-20 EOD (supplied horizon ~19:05)"
        ),
        "visible_through": "2025-10-20 ~19:05",
        "completeness": "COMPLETE_AT_SUPPLIED_SOURCE_HORIZON",
        "next_ingest": "2025-10-21",
    },
]
GROWTH_TRACKER_SOURCE_GAPS = {
    "2026-09-24": {
        "narrative_source_status": "ORIGINAL_MISSING",
        "runtime_artifacts": [
            {
                "relative_path": (
                    "Growth Engine Runtime/Daily/"
                    "GE_Current_Day_Event_Register_2026-09-24.jsonl"
                ),
                "sha256": (
                    "594f6b75af0779500ea135669036dc391"
                    "b363aefd11a67360c021613039da2ef"
                ),
                "source_class": "GROWTH_REPAIR_RUNTIME",
            },
            {
                "relative_path": (
                    "Growth Engine Runtime/Daily/"
                    "GE_Daily_State_2026-09-24.json"
                ),
                "sha256": (
                    "a935a79f0f5afe304122f7ece6d39717"
                    "e364ec5ab915d79019499484e5386d0a"
                ),
                "source_class": "GROWTH_REPAIR_RUNTIME",
            },
            {
                "relative_path": (
                    "Growth Engine Runtime/State/"
                    "GE_Next_Day_Boot_Checkpoint_2026-09-24.json"
                ),
                "sha256": (
                    "7cc76a0a0d0bcd7cf8dc1c8afe663f8"
                    "aa86a7e49e5ad2ccd1a879c6bf255a556"
                ),
                "source_class": "GROWTH_REPAIR_RUNTIME",
            },
        ],
    },
    "2026-09-25": {
        "narrative_source_status": "ORIGINAL_MISSING",
        "runtime_artifacts": [
            {
                "relative_path": (
                    "Growth Engine Runtime/State/"
                    "GE_Next_Day_Boot_Checkpoint_2026-09-25.json"
                ),
                "sha256": (
                    "a88fc2eca770ff371e789a238621e636f"
                    "e63e36d11ae19fe2614c436958aa26e"
                ),
                "source_class": "GROWTH_REPAIR_RUNTIME",
            },
        ],
    },
}


def _decode(raw: str | None, default: Any) -> Any:
    if raw is None:
        return default
    try:
        return json.loads(raw)
    except Exception:
        return default


def _json(value: Any) -> str:
    return json.dumps(value, sort_keys=True, ensure_ascii=False, default=str)


class RelationalHistorian:
    def __init__(self, store: RelationalCalibrationStore):
        self.store = store
        self._init_tables()

    def _init_tables(self) -> None:
        with self.store.connect() as c:
            c.executescript(
                """
                CREATE TABLE IF NOT EXISTS relational_episode_annotations (
                    annotation_id TEXT PRIMARY KEY,
                    relation_id TEXT NOT NULL,
                    episode_id TEXT NOT NULL,
                    version INTEGER NOT NULL,
                    active INTEGER NOT NULL,
                    context_regime TEXT NOT NULL,
                    domains_json TEXT NOT NULL,
                    control_role TEXT NOT NULL,
                    independence_key TEXT NOT NULL,
                    sampling_frame TEXT,
                    source_decision_id TEXT,
                    note TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    UNIQUE(relation_id,episode_id,version)
                );
                CREATE INDEX IF NOT EXISTS idx_rel_episode_annotation_active
                    ON relational_episode_annotations(
                        relation_id,active,context_regime,control_role
                    );

                CREATE TABLE IF NOT EXISTS relational_late_evidence_addenda (
                    addendum_id TEXT PRIMARY KEY,
                    relation_id TEXT NOT NULL,
                    close_date TEXT NOT NULL,
                    version INTEGER NOT NULL,
                    active INTEGER NOT NULL,
                    prior_addendum_id TEXT,
                    formal_freeze_id TEXT NOT NULL,
                    formal_freeze_sha256 TEXT NOT NULL,
                    formal_close_id TEXT NOT NULL,
                    frozen_source_horizon_sequence INTEGER NOT NULL,
                    new_evidence_event_id TEXT NOT NULL,
                    evidence_event_ids_json TEXT NOT NULL,
                    latest_ingest_sequence INTEGER NOT NULL,
                    status TEXT NOT NULL,
                    addendum_sha256 TEXT NOT NULL,
                    note TEXT NOT NULL,
                    metadata_json TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    UNIQUE(relation_id,close_date,version),
                    UNIQUE(relation_id,close_date,new_evidence_event_id)
                );
                CREATE INDEX IF NOT EXISTS idx_rel_late_evidence_addenda
                    ON relational_late_evidence_addenda(
                        relation_id,close_date,active,version DESC
                    );


                CREATE TABLE IF NOT EXISTS relational_calendar_alignments (
                    alignment_id TEXT PRIMARY KEY,
                    relation_id TEXT NOT NULL,
                    calendar_key TEXT NOT NULL,
                    historical_calendar_date TEXT NOT NULL,
                    current_calendar_date TEXT NOT NULL,
                    historical_snapshot_id TEXT NOT NULL,
                    current_snapshot_id TEXT NOT NULL,
                    historical_snapshot_sha256 TEXT NOT NULL,
                    current_snapshot_sha256 TEXT NOT NULL,
                    historical_model_epoch TEXT NOT NULL,
                    current_model_epoch TEXT NOT NULL,
                    historical_measurement_architecture TEXT NOT NULL,
                    current_measurement_architecture TEXT NOT NULL,
                    historical_coordinate_keys_json TEXT NOT NULL,
                    current_coordinate_keys_json TEXT NOT NULL,
                    shared_coordinate_keys_json TEXT NOT NULL,
                    historical_only_coordinate_keys_json TEXT NOT NULL,
                    current_only_coordinate_keys_json TEXT NOT NULL,
                    status TEXT NOT NULL,
                    alignment_fingerprint TEXT NOT NULL UNIQUE,
                    note TEXT NOT NULL,
                    metadata_json TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_rel_calendar_alignments
                    ON relational_calendar_alignments(
                        relation_id,calendar_key,current_calendar_date,
                        historical_calendar_date,created_at
                    );


                CREATE TABLE IF NOT EXISTS relational_gap_calculations (
                    gap_id TEXT PRIMARY KEY,
                    relation_id TEXT NOT NULL,
                    alignment_id TEXT NOT NULL,
                    alignment_fingerprint TEXT NOT NULL,
                    calendar_key TEXT NOT NULL,
                    historical_calendar_date TEXT NOT NULL,
                    current_calendar_date TEXT NOT NULL,
                    historical_snapshot_id TEXT NOT NULL,
                    current_snapshot_id TEXT NOT NULL,
                    historical_snapshot_sha256 TEXT NOT NULL,
                    current_snapshot_sha256 TEXT NOT NULL,
                    historical_measurement_architecture TEXT NOT NULL,
                    current_measurement_architecture TEXT NOT NULL,
                    calculation_policy TEXT NOT NULL,
                    coordinate_results_json TEXT NOT NULL,
                    numeric_coordinate_keys_json TEXT NOT NULL,
                    unresolved_coordinate_keys_json TEXT NOT NULL,
                    status TEXT NOT NULL,
                    gap_fingerprint TEXT NOT NULL UNIQUE,
                    note TEXT NOT NULL,
                    metadata_json TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_rel_gap_calculations
                    ON relational_gap_calculations(
                        relation_id,calendar_key,current_calendar_date,
                        historical_calendar_date,created_at
                    );
                CREATE INDEX IF NOT EXISTS idx_rel_gap_alignment
                    ON relational_gap_calculations(
                        alignment_id,created_at
                    );


                CREATE TABLE IF NOT EXISTS relational_gap_velocities (
                    velocity_id TEXT PRIMARY KEY,
                    relation_id TEXT NOT NULL,
                    prior_gap_id TEXT NOT NULL,
                    later_gap_id TEXT NOT NULL,
                    prior_gap_fingerprint TEXT NOT NULL,
                    later_gap_fingerprint TEXT NOT NULL,
                    prior_alignment_id TEXT NOT NULL,
                    later_alignment_id TEXT NOT NULL,
                    prior_historical_calendar_date TEXT NOT NULL,
                    later_historical_calendar_date TEXT NOT NULL,
                    prior_current_calendar_date TEXT NOT NULL,
                    later_current_calendar_date TEXT NOT NULL,
                    historical_measurement_architecture TEXT NOT NULL,
                    current_measurement_architecture TEXT NOT NULL,
                    calculation_policy TEXT NOT NULL,
                    coordinate_results_json TEXT NOT NULL,
                    numeric_coordinate_keys_json TEXT NOT NULL,
                    unresolved_coordinate_keys_json TEXT NOT NULL,
                    status TEXT NOT NULL,
                    velocity_fingerprint TEXT NOT NULL UNIQUE,
                    note TEXT NOT NULL,
                    metadata_json TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_rel_gap_velocities
                    ON relational_gap_velocities(
                        relation_id,later_current_calendar_date,
                        prior_current_calendar_date,created_at
                    );
                CREATE INDEX IF NOT EXISTS idx_rel_gap_velocity_pair
                    ON relational_gap_velocities(
                        prior_gap_id,later_gap_id,created_at
                    );


                CREATE TABLE IF NOT EXISTS relational_morphology_comparisons (
                    morphology_id TEXT PRIMARY KEY,
                    relation_id TEXT NOT NULL,
                    alignment_id TEXT NOT NULL,
                    alignment_fingerprint TEXT NOT NULL,
                    calendar_key TEXT NOT NULL,
                    historical_calendar_date TEXT NOT NULL,
                    current_calendar_date TEXT NOT NULL,
                    historical_snapshot_id TEXT NOT NULL,
                    current_snapshot_id TEXT NOT NULL,
                    historical_snapshot_sha256 TEXT NOT NULL,
                    current_snapshot_sha256 TEXT NOT NULL,
                    knowledge_cutoff TEXT NOT NULL,
                    historical_event_pattern_sha256 TEXT NOT NULL,
                    current_event_pattern_sha256 TEXT NOT NULL,
                    comparison_policy TEXT NOT NULL,
                    historical_state_features_json TEXT NOT NULL,
                    current_state_features_json TEXT NOT NULL,
                    historical_event_features_json TEXT NOT NULL,
                    current_event_features_json TEXT NOT NULL,
                    state_comparison_json TEXT NOT NULL,
                    event_comparison_json TEXT NOT NULL,
                    historical_state_summary_json TEXT NOT NULL,
                    current_state_summary_json TEXT NOT NULL,
                    historical_event_summary_json TEXT NOT NULL,
                    current_event_summary_json TEXT NOT NULL,
                    status TEXT NOT NULL,
                    morphology_fingerprint TEXT NOT NULL UNIQUE,
                    note TEXT NOT NULL,
                    metadata_json TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_rel_morphology_comparisons
                    ON relational_morphology_comparisons(
                        relation_id,calendar_key,current_calendar_date,
                        historical_calendar_date,created_at
                    );
                CREATE INDEX IF NOT EXISTS idx_rel_morphology_alignment
                    ON relational_morphology_comparisons(
                        alignment_id,knowledge_cutoff,created_at
                    );


                CREATE TABLE IF NOT EXISTS relational_negative_control_searches (
                    search_id TEXT PRIMARY KEY,
                    relation_id TEXT NOT NULL,
                    candidate_key TEXT NOT NULL,
                    knowledge_cutoff TEXT NOT NULL,
                    context_regime TEXT,
                    domain TEXT,
                    search_policy TEXT NOT NULL,
                    source_manifest_sha256 TEXT NOT NULL,
                    results_json TEXT NOT NULL,
                    result_episode_ids_json TEXT NOT NULL,
                    independent_control_keys_json TEXT NOT NULL,
                    result_count INTEGER NOT NULL,
                    independent_control_count INTEGER NOT NULL,
                    status TEXT NOT NULL,
                    search_fingerprint TEXT NOT NULL UNIQUE,
                    note TEXT NOT NULL,
                    metadata_json TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_rel_negative_control_searches
                    ON relational_negative_control_searches(
                        relation_id,candidate_key,created_at
                    );
                CREATE INDEX IF NOT EXISTS idx_rel_negative_control_filters
                    ON relational_negative_control_searches(
                        relation_id,context_regime,domain,created_at
                    );


                CREATE TABLE IF NOT EXISTS relational_contradictory_example_searches (
                    search_id TEXT PRIMARY KEY,
                    relation_id TEXT NOT NULL,
                    claim_key TEXT NOT NULL,
                    knowledge_cutoff TEXT NOT NULL,
                    context_regime TEXT,
                    domain TEXT,
                    search_policy TEXT NOT NULL,
                    source_manifest_sha256 TEXT NOT NULL,
                    results_json TEXT NOT NULL,
                    result_episode_ids_json TEXT NOT NULL,
                    independent_contradiction_keys_json TEXT NOT NULL,
                    result_count INTEGER NOT NULL,
                    independent_contradiction_count INTEGER NOT NULL,
                    status TEXT NOT NULL,
                    search_fingerprint TEXT NOT NULL UNIQUE,
                    note TEXT NOT NULL,
                    metadata_json TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_rel_contradictory_example_searches
                    ON relational_contradictory_example_searches(
                        relation_id,claim_key,created_at
                    );
                CREATE INDEX IF NOT EXISTS idx_rel_contradictory_example_filters
                    ON relational_contradictory_example_searches(
                        relation_id,context_regime,domain,created_at
                    );


                CREATE TABLE IF NOT EXISTS relational_regime_analogue_searches (
                    search_id TEXT PRIMARY KEY,
                    relation_id TEXT NOT NULL,
                    current_episode_id TEXT NOT NULL,
                    knowledge_cutoff TEXT NOT NULL,
                    match_policy TEXT NOT NULL,
                    current_signature_json TEXT NOT NULL,
                    source_manifest_sha256 TEXT NOT NULL,
                    results_json TEXT NOT NULL,
                    result_episode_ids_json TEXT NOT NULL,
                    independent_analogue_keys_json TEXT NOT NULL,
                    result_count INTEGER NOT NULL,
                    independent_analogue_count INTEGER NOT NULL,
                    exact_match_count INTEGER NOT NULL,
                    compatible_match_count INTEGER NOT NULL,
                    context_only_match_count INTEGER NOT NULL,
                    status TEXT NOT NULL,
                    search_fingerprint TEXT NOT NULL UNIQUE,
                    note TEXT NOT NULL,
                    metadata_json TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_rel_regime_analogue_searches
                    ON relational_regime_analogue_searches(
                        relation_id,current_episode_id,created_at
                    );


                CREATE TABLE IF NOT EXISTS relational_outcome_blind_reconstructions (
                    reconstruction_id TEXT PRIMARY KEY,
                    relation_id TEXT NOT NULL,
                    historical_cutoff TEXT NOT NULL,
                    decoder_policy TEXT NOT NULL,
                    source_manifest_sha256 TEXT NOT NULL,
                    events_json TEXT NOT NULL,
                    event_ids_json TEXT NOT NULL,
                    text_payload_refs_json TEXT NOT NULL,
                    actions_json TEXT NOT NULL,
                    annotation_versions_json TEXT NOT NULL,
                    episodes_json TEXT NOT NULL,
                    event_count INTEGER NOT NULL,
                    text_payload_count INTEGER NOT NULL,
                    action_count INTEGER NOT NULL,
                    episode_count INTEGER NOT NULL,
                    status TEXT NOT NULL,
                    reconstruction_fingerprint TEXT NOT NULL UNIQUE,
                    note TEXT NOT NULL,
                    metadata_json TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_rel_outcome_blind_reconstructions
                    ON relational_outcome_blind_reconstructions(
                        relation_id,historical_cutoff,created_at
                    );


                CREATE TABLE IF NOT EXISTS relational_source_bounded_history_assessments (
                    assessment_id TEXT PRIMARY KEY,
                    relation_id TEXT NOT NULL,
                    reconstruction_id TEXT NOT NULL,
                    historical_cutoff TEXT NOT NULL,
                    reconstruction_fingerprint TEXT NOT NULL,
                    coverage_policy TEXT NOT NULL,
                    source_horizon_json TEXT NOT NULL,
                    coverage_summary_json TEXT NOT NULL,
                    known_coverage_keys_json TEXT NOT NULL,
                    bounded_coverage_keys_json TEXT NOT NULL,
                    events_without_coverage_json TEXT NOT NULL,
                    event_count INTEGER NOT NULL,
                    coverage_declared_event_count INTEGER NOT NULL,
                    status TEXT NOT NULL,
                    assessment_fingerprint TEXT NOT NULL UNIQUE,
                    note TEXT NOT NULL,
                    metadata_json TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_rel_source_bounded_history
                    ON relational_source_bounded_history_assessments(
                        relation_id,historical_cutoff,created_at
                    );
                CREATE INDEX IF NOT EXISTS idx_rel_source_bounded_reconstruction
                    ON relational_source_bounded_history_assessments(
                        reconstruction_id,created_at
                    );


                CREATE TABLE IF NOT EXISTS relational_historical_live_lane_receipts (
                    receipt_id TEXT PRIMARY KEY,
                    relation_id TEXT NOT NULL,
                    observed_at TEXT NOT NULL,
                    namespace_manifest_sha256 TEXT NOT NULL,
                    historical_event_ids_json TEXT NOT NULL,
                    live_event_ids_json TEXT NOT NULL,
                    historical_temporal_sample_ids_json TEXT NOT NULL,
                    live_temporal_sample_ids_json TEXT NOT NULL,
                    historical_snapshot_ids_json TEXT NOT NULL,
                    live_snapshot_ids_json TEXT NOT NULL,
                    cross_lane_references_json TEXT NOT NULL,
                    excluded_event_ids_json TEXT NOT NULL,
                    historical_event_count INTEGER NOT NULL,
                    live_event_count INTEGER NOT NULL,
                    cross_lane_reference_count INTEGER NOT NULL,
                    status TEXT NOT NULL,
                    isolation_fingerprint TEXT NOT NULL UNIQUE,
                    note TEXT NOT NULL,
                    metadata_json TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_rel_historical_live_lane_receipts
                    ON relational_historical_live_lane_receipts(
                        relation_id,observed_at,created_at
                    );


                CREATE TABLE IF NOT EXISTS relational_late_history_reconstructions (
                    reconstruction_id TEXT PRIMARY KEY,
                    relation_id TEXT NOT NULL,
                    close_date TEXT NOT NULL,
                    addendum_id TEXT NOT NULL,
                    addendum_version INTEGER NOT NULL,
                    addendum_sha256 TEXT NOT NULL,
                    formal_freeze_id TEXT NOT NULL,
                    formal_freeze_sha256 TEXT NOT NULL,
                    frozen_source_horizon_sequence INTEGER NOT NULL,
                    source_manifest_sha256 TEXT NOT NULL,
                    baseline_event_ids_json TEXT NOT NULL,
                    late_event_ids_json TEXT NOT NULL,
                    ordered_event_ids_json TEXT NOT NULL,
                    ordered_events_json TEXT NOT NULL,
                    insertion_points_json TEXT NOT NULL,
                    baseline_event_count INTEGER NOT NULL,
                    late_event_count INTEGER NOT NULL,
                    event_count INTEGER NOT NULL,
                    status TEXT NOT NULL,
                    reconstruction_fingerprint TEXT NOT NULL UNIQUE,
                    note TEXT NOT NULL,
                    metadata_json TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_rel_late_history_reconstructions
                    ON relational_late_history_reconstructions(
                        relation_id,close_date,addendum_version,created_at
                    );
                CREATE INDEX IF NOT EXISTS idx_rel_late_history_addendum
                    ON relational_late_history_reconstructions(
                        addendum_id,created_at
                    );


                CREATE TABLE IF NOT EXISTS relational_sampling_bias_assessments (
                    assessment_id TEXT PRIMARY KEY,
                    relation_id TEXT NOT NULL,
                    query_json TEXT NOT NULL,
                    episode_ids_json TEXT NOT NULL,
                    sample_manifest_sha256 TEXT NOT NULL,
                    diagnostics_json TEXT NOT NULL,
                    flags_json TEXT NOT NULL,
                    episode_count INTEGER NOT NULL,
                    independent_anchor_count INTEGER NOT NULL,
                    flag_count INTEGER NOT NULL,
                    status TEXT NOT NULL,
                    assessment_fingerprint TEXT NOT NULL UNIQUE,
                    note TEXT NOT NULL,
                    metadata_json TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_rel_sampling_bias_assessments
                    ON relational_sampling_bias_assessments(
                        relation_id,created_at
                    );


                CREATE TABLE IF NOT EXISTS relational_historian_mode_boundaries (
                    boundary_id TEXT PRIMARY KEY,
                    relation_id TEXT NOT NULL,
                    requested_mode TEXT NOT NULL,
                    through_sequence INTEGER,
                    knowledge_cutoff TEXT,
                    prior_decision_id TEXT,
                    source_manifest_sha256 TEXT NOT NULL,
                    replay_fingerprint TEXT,
                    decision_manifest_json TEXT NOT NULL,
                    decision_ids_json TEXT NOT NULL,
                    status TEXT NOT NULL,
                    boundary_fingerprint TEXT NOT NULL UNIQUE,
                    note TEXT NOT NULL,
                    metadata_json TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_rel_historian_mode_boundaries
                    ON relational_historian_mode_boundaries(
                        relation_id,requested_mode,created_at
                    );
                CREATE INDEX IF NOT EXISTS idx_rel_historian_mode_prior
                    ON relational_historian_mode_boundaries(
                        relation_id,prior_decision_id,created_at
                    );


                CREATE TABLE IF NOT EXISTS relational_growth_tracker_source_guards (
                    assessment_id TEXT PRIMARY KEY,
                    relation_id TEXT NOT NULL,
                    local_date TEXT NOT NULL,
                    inventory_cutoff TEXT NOT NULL,
                    through_sequence INTEGER NOT NULL,
                    source_manifest_sha256 TEXT NOT NULL,
                    source_projection_json TEXT NOT NULL,
                    indexed_event_ids_json TEXT NOT NULL,
                    narrative_source_count INTEGER NOT NULL,
                    runtime_source_count INTEGER NOT NULL,
                    status TEXT NOT NULL,
                    assessment_fingerprint TEXT NOT NULL UNIQUE,
                    note TEXT NOT NULL,
                    metadata_json TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_rel_growth_tracker_source_guards
                    ON relational_growth_tracker_source_guards(
                        relation_id,local_date,through_sequence,created_at
                    );


                CREATE TABLE IF NOT EXISTS relational_historical_reconstruction_cursors (
                    cursor_id TEXT PRIMARY KEY,
                    relation_id TEXT NOT NULL,
                    source_cutoff TEXT NOT NULL,
                    complete_through TEXT NOT NULL,
                    visible_through TEXT NOT NULL,
                    completeness TEXT NOT NULL,
                    next_ingest TEXT NOT NULL,
                    controlling_source_id TEXT NOT NULL,
                    source_candidates_json TEXT NOT NULL,
                    stale_source_ids_json TEXT NOT NULL,
                    source_manifest_sha256 TEXT NOT NULL,
                    status TEXT NOT NULL,
                    cursor_fingerprint TEXT NOT NULL UNIQUE,
                    note TEXT NOT NULL,
                    metadata_json TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_rel_historical_reconstruction_cursors
                    ON relational_historical_reconstruction_cursors(
                        relation_id,source_cutoff,created_at
                    );
                """
            )

    def annotate_episode(
        self,
        *,
        relation_id: str,
        episode_id: str,
        context_regime: str,
        domains: list[str] | None = None,
        control_role: str = "unknown",
        independence_key: str | None = None,
        sampling_frame: str | None = None,
        source_decision_id: str | None = None,
        note: str = "",
        actor: str = "owner",
    ) -> dict[str, Any]:
        relation_id = str(relation_id or "").strip()
        episode_id = str(episode_id or "").strip()
        context_regime = str(context_regime or "unknown").strip().lower()
        control_role = str(control_role or "unknown").strip().lower()
        if control_role not in CONTROL_ROLES:
            raise ValueError("unsupported control_role")
        if not relation_id or not episode_id:
            raise ValueError("relation_id and episode_id are required")
        clean_domains = sorted(
            {
                str(value or "").strip().lower()
                for value in (domains or [])
                if str(value or "").strip()
            }
        )
        with self.store.connect() as c:
            exists = c.execute(
                """
                SELECT 1 FROM evidence_events
                WHERE relation_id=? AND episode_id=?
                LIMIT 1
                """,
                (relation_id, episode_id),
            ).fetchone()
            if exists is None:
                raise KeyError(episode_id)
            current = c.execute(
                """
                SELECT MAX(version) AS version
                FROM relational_episode_annotations
                WHERE relation_id=? AND episode_id=?
                """,
                (relation_id, episode_id),
            ).fetchone()
            version = int(current["version"] or 0) + 1
            c.execute(
                """
                UPDATE relational_episode_annotations
                SET active=0
                WHERE relation_id=? AND episode_id=? AND active=1
                """,
                (relation_id, episode_id),
            )
            annotation_id = "rel-hist-" + uuid.uuid4().hex
            c.execute(
                """
                INSERT INTO relational_episode_annotations(
                    annotation_id,relation_id,episode_id,version,active,
                    context_regime,domains_json,control_role,independence_key,
                    sampling_frame,source_decision_id,note,created_at
                ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)
                """,
                (
                    annotation_id,
                    relation_id,
                    episode_id,
                    version,
                    1,
                    context_regime,
                    _json(clean_domains),
                    control_role,
                    str(independence_key or episode_id).strip(),
                    str(sampling_frame or "").strip() or None,
                    str(source_decision_id or "").strip() or None,
                    str(note or "").strip()[:8000],
                    now(),
                ),
            )
            self.store._audit(
                c,
                relation_id,
                "HISTORIAN_EPISODE_ANNOTATED",
                "historian_episode",
                annotation_id,
                actor=actor,
                payload={
                    "episode_id": episode_id,
                    "version": version,
                    "context_regime": context_regime,
                    "control_role": control_role,
                    "independence_key": str(independence_key or episode_id).strip(),
                },
            )
            row = c.execute(
                """
                SELECT * FROM relational_episode_annotations
                WHERE annotation_id=?
                """,
                (annotation_id,),
            ).fetchone()
        return self._annotation(row)

    @staticmethod
    def _annotation(row) -> dict[str, Any]:
        item = dict(row)
        item["active"] = bool(item["active"])
        item["domains"] = _decode(item.pop("domains_json"), [])
        return item

    def _episode_rows(
        self,
        relation_id: str,
        *,
        runtime_eligible_only: bool = False,
    ) -> tuple[list[Any], list[Any], list[Any]]:
        with self.store.connect() as c:
            event_where = (
                "WHERE relation_id=? AND runtime_eligible=1"
                if runtime_eligible_only
                else "WHERE relation_id=?"
            )
            events = c.execute(
                f"""
                SELECT * FROM evidence_events
                {event_where}
                ORDER BY event_time,ingest_sequence
                """,
                (relation_id,),
            ).fetchall()
            actions = c.execute(
                """
                SELECT * FROM action_observations
                WHERE relation_id=?
                ORDER BY created_at
                """,
                (relation_id,),
            ).fetchall()
            annotations = c.execute(
                """
                SELECT * FROM relational_episode_annotations
                WHERE relation_id=? AND active=1
                ORDER BY created_at
                """,
                (relation_id,),
            ).fetchall()
        return list(events), list(actions), list(annotations)

    @staticmethod
    def _coverage_summary(events: list[Any]) -> dict[str, Any]:
        keys: Counter[str] = Counter()
        known: Counter[str] = Counter()
        for row in events:
            coverage = _decode(row["coverage_json"], {})
            if not isinstance(coverage, dict):
                continue
            for key, value in coverage.items():
                keys[str(key)] += 1
                if value not in (None, "", "unknown", False):
                    known[str(key)] += 1
        return {
            key: {
                "reported_in_events": int(keys[key]),
                "known_or_present": int(known[key]),
            }
            for key in sorted(keys)
        }

    @staticmethod
    def _late_addendum_item(row) -> dict[str, Any]:
        item = dict(row)
        item["active"] = bool(item["active"])
        item["evidence_event_ids"] = _decode(
            item.pop("evidence_event_ids_json"), []
        )
        item["metadata"] = _decode(item.pop("metadata_json"), {})
        item["schema"] = LATE_EVIDENCE_ADDENDUM_SCHEMA
        item["owner"] = "LateEvidenceHandler"
        return item

    @staticmethod
    def _late_addendum_core(
        *,
        addendum_id: str,
        relation_id: str,
        close_date: str,
        version: int,
        prior_addendum_id: str | None,
        formal_freeze_id: str,
        formal_freeze_sha256: str,
        formal_close_id: str,
        frozen_source_horizon_sequence: int,
        new_evidence_event_id: str,
        evidence_event_ids: list[str],
        latest_ingest_sequence: int,
    ) -> dict[str, Any]:
        return {
            "schema": LATE_EVIDENCE_ADDENDUM_SCHEMA,
            "owner": "LateEvidenceHandler",
            "addendum_id": addendum_id,
            "relation_id": relation_id,
            "close_date": close_date,
            "version": int(version),
            "prior_addendum_id": prior_addendum_id,
            "formal_freeze_id": formal_freeze_id,
            "formal_freeze_sha256": formal_freeze_sha256,
            "formal_close_id": formal_close_id,
            "frozen_source_horizon_sequence":
                int(frozen_source_horizon_sequence),
            "new_evidence_event_id": new_evidence_event_id,
            "evidence_event_ids": list(evidence_event_ids),
            "latest_ingest_sequence": int(latest_ingest_sequence),
            "status": "HISTORICAL_ADDENDUM",
            "policy": {
                "formal_history_rewritten": False,
                "frozen_source_horizon_rewritten": False,
                "source_evidence_mutated": False,
                "runtime_eligibility_changed": False,
                "reanalysis_performed": False,
                "historical_reconstruction_performed": False,
            },
        }

    def list_late_evidence_addenda(
        self,
        relation_id: str,
        *,
        close_date: str | None = None,
        active_only: bool = False,
        limit: int = 200,
    ) -> list[dict[str, Any]]:
        self.store.get_relation(relation_id)
        where = ["relation_id=?"]
        args: list[Any] = [str(relation_id).strip()]
        if close_date:
            where.append("close_date=?")
            args.append(str(close_date).strip())
        if active_only:
            where.append("active=1")
        args.append(max(1, min(1000, int(limit))))
        with self.store.connect() as c:
            rows = c.execute(
                f"""
                SELECT * FROM relational_late_evidence_addenda
                WHERE {" AND ".join(where)}
                ORDER BY close_date DESC,version DESC
                LIMIT ?
                """,
                tuple(args),
            ).fetchall()
        return [self._late_addendum_item(row) for row in rows]

    def record_late_evidence_addendum(
        self,
        *,
        relation_id: str,
        close_date: str,
        evidence_event_id: str,
        note: str = "",
        actor: str = "system",
    ) -> dict[str, Any]:
        relation_id = str(relation_id or "").strip()
        close_date = str(close_date or "").strip()
        evidence_event_id = str(evidence_event_id or "").strip()
        if not relation_id or not close_date or not evidence_event_id:
            raise ValueError(
                "relation_id, close_date and evidence_event_id are required"
            )
        self.store.get_relation(relation_id)

        with self.store.connect() as c:
            freeze_store = c.execute(
                """
                SELECT 1 FROM sqlite_master
                WHERE type='table'
                  AND name='relational_formal_eod_freezes'
                """
            ).fetchone()
            if freeze_store is None:
                raise ValueError(
                    LATE_EVIDENCE_ADDENDUM_ERROR
                    + ": formal EOD freeze store unavailable"
                )
            freeze = c.execute(
                """
                SELECT * FROM relational_formal_eod_freezes
                WHERE relation_id=? AND close_date=?
                """,
                (relation_id, close_date),
            ).fetchone()
            if freeze is None:
                raise ValueError(
                    LATE_EVIDENCE_ADDENDUM_ERROR
                    + ": frozen formal close required"
                )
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
                    LATE_EVIDENCE_ADDENDUM_ERROR
                    + ": evidence belongs to another relation"
                )

            freeze_metadata = _decode(
                freeze["metadata_json"], {}
            )
            if (
                str(freeze["status"]) != "FROZEN"
                or freeze_metadata.get(
                    "later_recovered_same_day_evidence"
                )
                != "historical_addendum_only"
                or freeze_metadata.get(
                    "formal_close_is_immutable"
                )
                is not True
            ):
                raise ValueError(
                    LATE_EVIDENCE_ADDENDUM_ERROR
                    + ": formal freeze does not authorize addendum-only handling"
                )

            frozen_horizon = int(
                freeze["source_horizon_sequence"]
            )
            event_sequence = int(event["ingest_sequence"])
            if event_sequence <= frozen_horizon:
                raise ValueError(
                    LATE_EVIDENCE_ADDENDUM_ERROR
                    + ": evidence was already inside the frozen source horizon"
                )
            if str(event["event_time"])[:10] != close_date:
                raise ValueError(
                    LATE_EVIDENCE_ADDENDUM_ERROR
                    + ": late evidence must belong to the frozen local date"
                )

            duplicate = c.execute(
                """
                SELECT 1 FROM relational_late_evidence_addenda
                WHERE relation_id=? AND close_date=?
                  AND new_evidence_event_id=?
                """,
                (relation_id, close_date, evidence_event_id),
            ).fetchone()
            current = c.execute(
                """
                SELECT * FROM relational_late_evidence_addenda
                WHERE relation_id=? AND close_date=? AND active=1
                ORDER BY version DESC LIMIT 1
                """,
                (relation_id, close_date),
            ).fetchone()
            if duplicate is not None:
                if current is None:
                    raise RuntimeError(
                        LATE_EVIDENCE_ADDENDUM_ERROR
                        + ": addendum lineage has no active version"
                    )
                item = self._late_addendum_item(current)
                item["deduplicated"] = True
                return item

            prior_ids = (
                _decode(current["evidence_event_ids_json"], [])
                if current is not None
                else []
            )
            if evidence_event_id in prior_ids:
                item = self._late_addendum_item(current)
                item["deduplicated"] = True
                return item
            evidence_event_ids = [
                *[str(value) for value in prior_ids],
                evidence_event_id,
            ]
            version = (
                int(current["version"]) + 1
                if current is not None
                else 1
            )
            prior_addendum_id = (
                str(current["addendum_id"])
                if current is not None
                else None
            )
            latest_ingest_sequence = max(
                [
                    int(current["latest_ingest_sequence"])
                    if current is not None
                    else frozen_horizon,
                    event_sequence,
                ]
            )
            addendum_id = "rel-late-addendum-" + uuid.uuid4().hex
            core = self._late_addendum_core(
                addendum_id=addendum_id,
                relation_id=relation_id,
                close_date=close_date,
                version=version,
                prior_addendum_id=prior_addendum_id,
                formal_freeze_id=str(freeze["freeze_id"]),
                formal_freeze_sha256=str(
                    freeze["freeze_sha256"]
                ),
                formal_close_id=str(freeze["close_id"]),
                frozen_source_horizon_sequence=frozen_horizon,
                new_evidence_event_id=evidence_event_id,
                evidence_event_ids=evidence_event_ids,
                latest_ingest_sequence=latest_ingest_sequence,
            )
            addendum_sha256 = hashlib.sha256(
                _json(core).encode("utf-8")
            ).hexdigest()
            metadata = {
                "source_architecture": "RC7 bitemporal architecture",
                "source_capability": "CAP-046",
                "late_event_time": str(event["event_time"]),
                "late_available_to_engine_at":
                    str(event["available_to_engine_at"]),
                "late_ingested_at": str(event["ingested_at"]),
                "late_event_origin": str(event["event_origin"]),
                "late_event_runtime_eligible":
                    bool(event["runtime_eligible"]),
                "baseline_freeze_status": str(freeze["status"]),
                "formal_history_rewritten": False,
                "frozen_source_horizon_rewritten": False,
                "source_evidence_mutated": False,
                "runtime_eligibility_changed": False,
                "reanalysis_performed": False,
                "historical_reconstruction_performed": False,
                "historical_reconstruction_owner":
                    "transaction 86 / Late History Handler",
            }
            created_at = now()
            if current is not None:
                c.execute(
                    """
                    UPDATE relational_late_evidence_addenda
                    SET active=0
                    WHERE addendum_id=? AND active=1
                    """,
                    (prior_addendum_id,),
                )
            c.execute(
                """
                INSERT INTO relational_late_evidence_addenda(
                    addendum_id,relation_id,close_date,version,active,
                    prior_addendum_id,formal_freeze_id,
                    formal_freeze_sha256,formal_close_id,
                    frozen_source_horizon_sequence,
                    new_evidence_event_id,evidence_event_ids_json,
                    latest_ingest_sequence,status,addendum_sha256,
                    note,metadata_json,created_at
                ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                """,
                (
                    addendum_id,
                    relation_id,
                    close_date,
                    version,
                    1,
                    prior_addendum_id,
                    str(freeze["freeze_id"]),
                    str(freeze["freeze_sha256"]),
                    str(freeze["close_id"]),
                    frozen_horizon,
                    evidence_event_id,
                    _json(evidence_event_ids),
                    latest_ingest_sequence,
                    "HISTORICAL_ADDENDUM",
                    addendum_sha256,
                    str(note or "").strip()[:8000],
                    _json(metadata),
                    created_at,
                ),
            )
            self.store._audit(
                c,
                relation_id,
                "HISTORIAN_LATE_EVIDENCE_ADDENDUM_RECORDED",
                "historian_late_evidence_addendum",
                addendum_id,
                actor=actor,
                payload={
                    "close_date": close_date,
                    "version": version,
                    "formal_freeze_id": str(
                        freeze["freeze_id"]
                    ),
                    "frozen_source_horizon_sequence":
                        frozen_horizon,
                    "new_evidence_event_id": evidence_event_id,
                    "new_evidence_ingest_sequence":
                        event_sequence,
                    "formal_history_rewritten": False,
                },
            )
            row = c.execute(
                """
                SELECT * FROM relational_late_evidence_addenda
                WHERE addendum_id=?
                """,
                (addendum_id,),
            ).fetchone()

        item = self._late_addendum_item(row)
        verification = self.verify_late_evidence_addendum(
            addendum_id
        )
        if not verification["ok"]:
            raise RuntimeError(
                LATE_EVIDENCE_ADDENDUM_ERROR
                + ": addendum readback verification failed"
            )
        item["deduplicated"] = False
        item["verification"] = verification
        return item

    def verify_late_evidence_addendum(
        self,
        addendum_id: str,
    ) -> dict[str, Any]:
        addendum_id = str(addendum_id or "").strip()
        with self.store.connect() as c:
            row = c.execute(
                """
                SELECT * FROM relational_late_evidence_addenda
                WHERE addendum_id=?
                """,
                (addendum_id,),
            ).fetchone()
            if row is None:
                return {
                    "ok": False,
                    "schema": LATE_EVIDENCE_ADDENDUM_SCHEMA,
                    "errors": ["missing_addendum"],
                }
            item = self._late_addendum_item(row)
            freeze = c.execute(
                """
                SELECT * FROM relational_formal_eod_freezes
                WHERE freeze_id=?
                """,
                (item["formal_freeze_id"],),
            ).fetchone()
            placeholders = ",".join(
                "?" for _ in item["evidence_event_ids"]
            )
            events = (
                c.execute(
                    f"""
                    SELECT * FROM evidence_events
                    WHERE event_id IN ({placeholders})
                    """,
                    tuple(item["evidence_event_ids"]),
                ).fetchall()
                if placeholders
                else []
            )
            prior = (
                c.execute(
                    """
                    SELECT * FROM relational_late_evidence_addenda
                    WHERE addendum_id=?
                    """,
                    (item["prior_addendum_id"],),
                ).fetchone()
                if item["prior_addendum_id"]
                else None
            )

        errors: list[str] = []
        core = self._late_addendum_core(
            addendum_id=item["addendum_id"],
            relation_id=item["relation_id"],
            close_date=item["close_date"],
            version=int(item["version"]),
            prior_addendum_id=item["prior_addendum_id"],
            formal_freeze_id=item["formal_freeze_id"],
            formal_freeze_sha256=item["formal_freeze_sha256"],
            formal_close_id=item["formal_close_id"],
            frozen_source_horizon_sequence=int(
                item["frozen_source_horizon_sequence"]
            ),
            new_evidence_event_id=item[
                "new_evidence_event_id"
            ],
            evidence_event_ids=item["evidence_event_ids"],
            latest_ingest_sequence=int(
                item["latest_ingest_sequence"]
            ),
        )
        expected_hash = hashlib.sha256(
            _json(core).encode("utf-8")
        ).hexdigest()
        if item["addendum_sha256"] != expected_hash:
            errors.append("addendum_hash_mismatch")
        if item["status"] != "HISTORICAL_ADDENDUM":
            errors.append("invalid_addendum_status")
        if freeze is None:
            errors.append("formal_freeze_missing")
        else:
            freeze_metadata = _decode(
                freeze["metadata_json"], {}
            )
            if (
                str(freeze["relation_id"]) != item["relation_id"]
                or str(freeze["close_date"]) != item["close_date"]
                or str(freeze["close_id"])
                != item["formal_close_id"]
                or str(freeze["freeze_sha256"])
                != item["formal_freeze_sha256"]
                or int(freeze["source_horizon_sequence"])
                != int(item["frozen_source_horizon_sequence"])
                or str(freeze["status"]) != "FROZEN"
                or freeze_metadata.get(
                    "formal_close_is_immutable"
                )
                is not True
                or freeze_metadata.get(
                    "later_recovered_same_day_evidence"
                )
                != "historical_addendum_only"
            ):
                errors.append("formal_freeze_lineage_mismatch")

        event_map = {
            str(event["event_id"]): event
            for event in events
        }
        if len(event_map) != len(item["evidence_event_ids"]):
            errors.append("addendum_evidence_missing")
        sequences: list[int] = []
        for event_id in item["evidence_event_ids"]:
            event = event_map.get(str(event_id))
            if event is None:
                continue
            sequence = int(event["ingest_sequence"])
            sequences.append(sequence)
            if (
                str(event["relation_id"]) != item["relation_id"]
                or str(event["event_time"])[:10]
                != item["close_date"]
                or sequence
                <= int(item["frozen_source_horizon_sequence"])
            ):
                errors.append(
                    "late_evidence_lineage_mismatch"
                )
                break
        if (
            not item["evidence_event_ids"]
            or item["evidence_event_ids"][-1]
            != item["new_evidence_event_id"]
        ):
            errors.append("version_delta_mismatch")
        expected_latest = (
            max(sequences)
            if sequences
            else int(item["frozen_source_horizon_sequence"])
        )
        if int(item["latest_ingest_sequence"]) != expected_latest:
            errors.append("latest_ingest_sequence_mismatch")

        if int(item["version"]) == 1:
            if prior is not None or item["prior_addendum_id"] is not None:
                errors.append("invalid_initial_version_lineage")
            if len(item["evidence_event_ids"]) != 1:
                errors.append("invalid_initial_evidence_set")
        else:
            if prior is None:
                errors.append("prior_addendum_missing")
            else:
                prior_item = self._late_addendum_item(prior)
                if (
                    int(prior_item["version"])
                    != int(item["version"]) - 1
                    or prior_item["relation_id"] != item["relation_id"]
                    or prior_item["close_date"] != item["close_date"]
                    or prior_item["evidence_event_ids"]
                    != item["evidence_event_ids"][:-1]
                ):
                    errors.append("version_lineage_mismatch")

        metadata = item.get("metadata") or {}
        if (
            metadata.get("formal_history_rewritten") is not False
            or metadata.get("frozen_source_horizon_rewritten")
            is not False
            or metadata.get("source_evidence_mutated") is not False
            or metadata.get("runtime_eligibility_changed") is not False
            or metadata.get("reanalysis_performed") is not False
            or metadata.get("historical_reconstruction_performed")
            is not False
        ):
            errors.append("authority_boundary_mismatch")

        return {
            "ok": not errors,
            "schema": LATE_EVIDENCE_ADDENDUM_SCHEMA,
            "owner": "LateEvidenceHandler",
            "addendum_id": item["addendum_id"],
            "relation_id": item["relation_id"],
            "close_date": item["close_date"],
            "version": int(item["version"]),
            "active": bool(item["active"]),
            "formal_freeze_id": item["formal_freeze_id"],
            "formal_close_id": item["formal_close_id"],
            "frozen_source_horizon_sequence":
                int(item["frozen_source_horizon_sequence"]),
            "latest_ingest_sequence":
                int(item["latest_ingest_sequence"]),
            "evidence_event_count":
                len(item["evidence_event_ids"]),
            "errors": errors,
            "authority": {
                "formal_history_rewritten": False,
                "source_evidence_mutated": False,
                "runtime_eligibility_changed": False,
                "reanalysis_performed": False,
                "historical_reconstruction_performed": False,
            },
        }

    @staticmethod
    def _calendar_alignment_item(row: Any) -> dict[str, Any]:
        item = dict(row)
        for key in (
            "historical_coordinate_keys_json",
            "current_coordinate_keys_json",
            "shared_coordinate_keys_json",
            "historical_only_coordinate_keys_json",
            "current_only_coordinate_keys_json",
        ):
            item[key[:-5]] = _decode(item.pop(key), [])
        item["metadata"] = _decode(item.pop("metadata_json"), {})
        item["schema"] = CALENDAR_ALIGNMENT_SCHEMA
        item["owner"] = "Historian/ComparisonEngine"
        return item

    @staticmethod
    def _calendar_date(value: str, label: str) -> datetime.date:
        text = str(value or "").strip()
        try:
            return datetime.date.fromisoformat(text)
        except ValueError as exc:
            raise ValueError(
                CALENDAR_ALIGNMENT_ERROR
                + f": {label} must be YYYY-MM-DD"
            ) from exc

    @staticmethod
    def _snapshot_alignment_core(snapshot: dict[str, Any]) -> dict[str, Any]:
        coordinates = []
        for raw in snapshot.get("coordinates") or []:
            coordinates.append(
                {
                    "node_key": str(raw.get("node_key") or ""),
                    "coordinate_key": str(
                        raw.get("coordinate_key") or ""
                    ),
                    "value": raw.get("value"),
                    "live_value": raw.get("live_value"),
                    "floor_value": raw.get("floor_value"),
                    "upper_value": raw.get("upper_value"),
                    "confidence": raw.get("confidence"),
                    "observability": raw.get("observability"),
                    "source_type": raw.get("source_type"),
                    "status": raw.get("status"),
                    "gate_state": raw.get("gate_state"),
                    "ratchet_status": raw.get("ratchet_status"),
                }
            )
        coordinates.sort(
            key=lambda item: (
                item["node_key"],
                item["coordinate_key"],
            )
        )
        return {
            "snapshot_id": snapshot["snapshot_id"],
            "relation_id": snapshot["relation_id"],
            "snapshot_kind": snapshot["snapshot_kind"],
            "as_of_time": snapshot["as_of_time"],
            "model_epoch": snapshot["model_epoch"],
            "architecture_version": snapshot[
                "architecture_version"
            ],
            "measurement_architecture": snapshot[
                "measurement_architecture"
            ],
            "immutable": bool(snapshot["immutable"]),
            "parent_snapshot_id": snapshot.get(
                "parent_snapshot_id"
            ),
            "event_id": snapshot.get("event_id"),
            "coordinates": coordinates,
        }

    @classmethod
    def _snapshot_alignment_sha256(
        cls,
        snapshot: dict[str, Any],
    ) -> str:
        return hashlib.sha256(
            _json(
                cls._snapshot_alignment_core(snapshot)
            ).encode("utf-8")
        ).hexdigest()

    @staticmethod
    def _snapshot_coordinate_keys(
        snapshot: dict[str, Any],
    ) -> list[str]:
        return sorted(
            {
                str(item.get("node_key") or "")
                + "."
                + str(item.get("coordinate_key") or "")
                for item in snapshot.get("coordinates") or []
                if str(item.get("node_key") or "").strip()
                and str(item.get("coordinate_key") or "").strip()
            }
        )

    def align_calendar_locked_states(
        self,
        *,
        relation_id: str,
        historical_snapshot_id: str,
        current_snapshot_id: str,
        historical_calendar_date: str,
        current_calendar_date: str,
        note: str = "",
        actor: str = "system",
    ) -> dict[str, Any]:
        relation_id = str(relation_id or "").strip()
        historical_snapshot_id = str(
            historical_snapshot_id or ""
        ).strip()
        current_snapshot_id = str(
            current_snapshot_id or ""
        ).strip()
        if (
            not relation_id
            or not historical_snapshot_id
            or not current_snapshot_id
        ):
            raise ValueError(
                CALENDAR_ALIGNMENT_ERROR
                + ": relation_id and both snapshot ids are required"
            )
        if historical_snapshot_id == current_snapshot_id:
            raise ValueError(
                CALENDAR_ALIGNMENT_ERROR
                + ": historical and current snapshots must be distinct"
            )
        self.store.get_relation(relation_id)

        historical_date = self._calendar_date(
            historical_calendar_date,
            "historical_calendar_date",
        )
        current_date = self._calendar_date(
            current_calendar_date,
            "current_calendar_date",
        )
        if historical_date.year >= current_date.year:
            raise ValueError(
                CALENDAR_ALIGNMENT_ERROR
                + ": historical date must precede current era"
            )
        if (
            historical_date.month,
            historical_date.day,
        ) != (
            current_date.month,
            current_date.day,
        ):
            raise ValueError(
                CALENDAR_ALIGNMENT_ERROR
                + ": primary comparison requires the same calendar month-day"
            )
        calendar_key = current_date.strftime("%m-%d")

        historical = self.store.get_snapshot(
            historical_snapshot_id
        )
        current = self.store.get_snapshot(
            current_snapshot_id
        )
        for label, snapshot, expected_date in (
            ("historical", historical, historical_date),
            ("current", current, current_date),
        ):
            if str(snapshot["relation_id"]) != relation_id:
                raise ValueError(
                    CALENDAR_ALIGNMENT_ERROR
                    + f": {label} snapshot belongs to another relation"
                )
            snapshot_date = self._calendar_date(
                str(snapshot["as_of_time"])[:10],
                f"{label} snapshot as_of_time",
            )
            if snapshot_date != expected_date:
                raise ValueError(
                    CALENDAR_ALIGNMENT_ERROR
                    + f": {label} snapshot date does not match supplied calendar date"
                )

        historical_hash = self._snapshot_alignment_sha256(
            historical
        )
        current_hash = self._snapshot_alignment_sha256(
            current
        )
        historical_keys = self._snapshot_coordinate_keys(
            historical
        )
        current_keys = self._snapshot_coordinate_keys(
            current
        )
        historical_set = set(historical_keys)
        current_set = set(current_keys)
        shared_keys = sorted(
            historical_set & current_set
        )
        historical_only = sorted(
            historical_set - current_set
        )
        current_only = sorted(
            current_set - historical_set
        )

        fingerprint_payload = {
            "relation_id": relation_id,
            "calendar_key": calendar_key,
            "historical_calendar_date":
                historical_date.isoformat(),
            "current_calendar_date":
                current_date.isoformat(),
            "historical_snapshot_id":
                historical_snapshot_id,
            "current_snapshot_id": current_snapshot_id,
            "historical_snapshot_sha256":
                historical_hash,
            "current_snapshot_sha256": current_hash,
        }
        alignment_fingerprint = hashlib.sha256(
            _json(fingerprint_payload).encode("utf-8")
        ).hexdigest()

        with self.store.connect() as c:
            existing = c.execute(
                """
                SELECT * FROM relational_calendar_alignments
                WHERE alignment_fingerprint=?
                """,
                (alignment_fingerprint,),
            ).fetchone()
            if existing is not None:
                item = self._calendar_alignment_item(existing)
                item["deduplicated"] = True
                return item

            alignment_id = (
                "rel-calendar-alignment-" + uuid.uuid4().hex
            )
            metadata = {
                "source_cluster": "C06 Historical Live Comparison",
                "source_capability": "CAP-081",
                "alignment_mode": "CALENDAR_LOCK_PRIMARY",
                "historical_role_explicit": True,
                "current_role_explicit": True,
                "phase_shift_applied": False,
                "phase_shift_silently_substituted": False,
                "historical_lane_mutated": False,
                "live_lane_mutated": False,
                "source_evidence_mutated": False,
                "snapshot_values_recomputed": False,
                "gap_calculation_performed": False,
                "gap_calculation_owner": "transaction 78",
                "gap_velocity_performed": False,
                "gap_velocity_owner": "transaction 79",
                "morphology_comparison_performed": False,
                "morphology_comparison_owner": "transaction 80",
                "outcome_fit_calibration_performed": False,
                "historical_snapshot_kind":
                    historical["snapshot_kind"],
                "current_snapshot_kind":
                    current["snapshot_kind"],
                "historical_architecture_version":
                    historical["architecture_version"],
                "current_architecture_version":
                    current["architecture_version"],
                "historical_immutable":
                    bool(historical["immutable"]),
                "current_immutable":
                    bool(current["immutable"]),
                "partial_coordinate_coverage_allowed": True,
                "unknown_or_missing_coordinates_invented": False,
            }
            c.execute(
                """
                INSERT INTO relational_calendar_alignments(
                    alignment_id,relation_id,calendar_key,
                    historical_calendar_date,current_calendar_date,
                    historical_snapshot_id,current_snapshot_id,
                    historical_snapshot_sha256,
                    current_snapshot_sha256,
                    historical_model_epoch,current_model_epoch,
                    historical_measurement_architecture,
                    current_measurement_architecture,
                    historical_coordinate_keys_json,
                    current_coordinate_keys_json,
                    shared_coordinate_keys_json,
                    historical_only_coordinate_keys_json,
                    current_only_coordinate_keys_json,
                    status,alignment_fingerprint,note,
                    metadata_json,created_at
                ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                """,
                (
                    alignment_id,
                    relation_id,
                    calendar_key,
                    historical_date.isoformat(),
                    current_date.isoformat(),
                    historical_snapshot_id,
                    current_snapshot_id,
                    historical_hash,
                    current_hash,
                    str(historical["model_epoch"]),
                    str(current["model_epoch"]),
                    str(
                        historical[
                            "measurement_architecture"
                        ]
                    ),
                    str(
                        current[
                            "measurement_architecture"
                        ]
                    ),
                    _json(historical_keys),
                    _json(current_keys),
                    _json(shared_keys),
                    _json(historical_only),
                    _json(current_only),
                    "ALIGNED_CALENDAR_LOCK",
                    alignment_fingerprint,
                    str(note or "").strip()[:8000],
                    _json(metadata),
                    now(),
                ),
            )
            self.store._audit(
                c,
                relation_id,
                "HISTORIAN_CALENDAR_ALIGNMENT_RECORDED",
                "historian_calendar_alignment",
                alignment_id,
                actor=actor,
                payload={
                    "calendar_key": calendar_key,
                    "historical_calendar_date":
                        historical_date.isoformat(),
                    "current_calendar_date":
                        current_date.isoformat(),
                    "historical_snapshot_id":
                        historical_snapshot_id,
                    "current_snapshot_id":
                        current_snapshot_id,
                    "phase_shift_applied": False,
                    "gap_calculation_performed": False,
                },
            )
            row = c.execute(
                """
                SELECT * FROM relational_calendar_alignments
                WHERE alignment_id=?
                """,
                (alignment_id,),
            ).fetchone()

        item = self._calendar_alignment_item(row)
        verification = self.verify_calendar_alignment(
            alignment_id
        )
        if not verification["ok"]:
            raise RuntimeError(
                CALENDAR_ALIGNMENT_ERROR
                + ": alignment readback verification failed"
            )
        item["verification"] = verification
        item["deduplicated"] = False
        return item

    def list_calendar_alignments(
        self,
        relation_id: str,
        *,
        calendar_key: str | None = None,
        limit: int = 200,
    ) -> list[dict[str, Any]]:
        self.store.get_relation(relation_id)
        where = ["relation_id=?"]
        args: list[Any] = [str(relation_id).strip()]
        if calendar_key:
            where.append("calendar_key=?")
            args.append(str(calendar_key).strip())
        args.append(max(1, min(1000, int(limit))))
        with self.store.connect() as c:
            rows = c.execute(
                f"""
                SELECT * FROM relational_calendar_alignments
                WHERE {" AND ".join(where)}
                ORDER BY current_calendar_date DESC,
                         historical_calendar_date DESC,created_at DESC
                LIMIT ?
                """,
                tuple(args),
            ).fetchall()
        return [
            self._calendar_alignment_item(row)
            for row in rows
        ]

    def verify_calendar_alignment(
        self,
        alignment_id: str,
    ) -> dict[str, Any]:
        alignment_id = str(alignment_id or "").strip()
        with self.store.connect() as c:
            row = c.execute(
                """
                SELECT * FROM relational_calendar_alignments
                WHERE alignment_id=?
                """,
                (alignment_id,),
            ).fetchone()
        if row is None:
            return {
                "ok": False,
                "schema": CALENDAR_ALIGNMENT_SCHEMA,
                "errors": ["missing_alignment"],
            }
        item = self._calendar_alignment_item(row)
        errors: list[str] = []
        try:
            historical = self.store.get_snapshot(
                item["historical_snapshot_id"]
            )
            current = self.store.get_snapshot(
                item["current_snapshot_id"]
            )
        except KeyError:
            return {
                "ok": False,
                "schema": CALENDAR_ALIGNMENT_SCHEMA,
                "alignment_id": alignment_id,
                "errors": ["alignment_snapshot_missing"],
            }

        historical_date = self._calendar_date(
            item["historical_calendar_date"],
            "historical_calendar_date",
        )
        current_date = self._calendar_date(
            item["current_calendar_date"],
            "current_calendar_date",
        )
        if historical_date.year >= current_date.year:
            errors.append("historical_current_era_order_mismatch")
        if (
            historical_date.month,
            historical_date.day,
        ) != (
            current_date.month,
            current_date.day,
        ):
            errors.append("calendar_lock_mismatch")
        if item["calendar_key"] != current_date.strftime("%m-%d"):
            errors.append("calendar_key_mismatch")
        if str(historical["relation_id"]) != item["relation_id"]:
            errors.append("historical_relation_mismatch")
        if str(current["relation_id"]) != item["relation_id"]:
            errors.append("current_relation_mismatch")
        if (
            str(historical["as_of_time"])[:10]
            != item["historical_calendar_date"]
        ):
            errors.append("historical_snapshot_date_mismatch")
        if (
            str(current["as_of_time"])[:10]
            != item["current_calendar_date"]
        ):
            errors.append("current_snapshot_date_mismatch")
        if (
            self._snapshot_alignment_sha256(historical)
            != item["historical_snapshot_sha256"]
        ):
            errors.append("historical_snapshot_hash_mismatch")
        if (
            self._snapshot_alignment_sha256(current)
            != item["current_snapshot_sha256"]
        ):
            errors.append("current_snapshot_hash_mismatch")
        if (
            str(historical["model_epoch"])
            != item["historical_model_epoch"]
        ):
            errors.append("historical_model_epoch_mismatch")
        if (
            str(current["model_epoch"])
            != item["current_model_epoch"]
        ):
            errors.append("current_model_epoch_mismatch")
        if (
            str(historical["measurement_architecture"])
            != item["historical_measurement_architecture"]
        ):
            errors.append(
                "historical_measurement_architecture_mismatch"
            )
        if (
            str(current["measurement_architecture"])
            != item["current_measurement_architecture"]
        ):
            errors.append(
                "current_measurement_architecture_mismatch"
            )

        fingerprint_payload = {
            "relation_id": item["relation_id"],
            "calendar_key": item["calendar_key"],
            "historical_calendar_date":
                item["historical_calendar_date"],
            "current_calendar_date":
                item["current_calendar_date"],
            "historical_snapshot_id":
                item["historical_snapshot_id"],
            "current_snapshot_id":
                item["current_snapshot_id"],
            "historical_snapshot_sha256":
                item["historical_snapshot_sha256"],
            "current_snapshot_sha256":
                item["current_snapshot_sha256"],
        }
        expected_fingerprint = hashlib.sha256(
            _json(fingerprint_payload).encode("utf-8")
        ).hexdigest()
        if item["alignment_fingerprint"] != expected_fingerprint:
            errors.append("alignment_fingerprint_mismatch")
        if item["status"] != "ALIGNED_CALENDAR_LOCK":
            errors.append("alignment_status_mismatch")

        historical_keys = self._snapshot_coordinate_keys(
            historical
        )
        current_keys = self._snapshot_coordinate_keys(
            current
        )
        if historical_keys != item["historical_coordinate_keys"]:
            errors.append("historical_coordinate_coverage_mismatch")
        if current_keys != item["current_coordinate_keys"]:
            errors.append("current_coordinate_coverage_mismatch")
        if sorted(set(historical_keys) & set(current_keys)) != item[
            "shared_coordinate_keys"
        ]:
            errors.append("shared_coordinate_coverage_mismatch")
        if sorted(set(historical_keys) - set(current_keys)) != item[
            "historical_only_coordinate_keys"
        ]:
            errors.append(
                "historical_only_coordinate_coverage_mismatch"
            )
        if sorted(set(current_keys) - set(historical_keys)) != item[
            "current_only_coordinate_keys"
        ]:
            errors.append(
                "current_only_coordinate_coverage_mismatch"
            )

        metadata = item.get("metadata") or {}
        if (
            metadata.get("alignment_mode")
            != "CALENDAR_LOCK_PRIMARY"
            or metadata.get("phase_shift_applied") is not False
            or metadata.get(
                "phase_shift_silently_substituted"
            ) is not False
            or metadata.get("historical_lane_mutated") is not False
            or metadata.get("live_lane_mutated") is not False
            or metadata.get("source_evidence_mutated") is not False
            or metadata.get("snapshot_values_recomputed") is not False
            or metadata.get("gap_calculation_performed") is not False
            or metadata.get("gap_velocity_performed") is not False
            or metadata.get("morphology_comparison_performed") is not False
            or metadata.get("outcome_fit_calibration_performed") is not False
        ):
            errors.append("alignment_authority_boundary_mismatch")

        return {
            "ok": not errors,
            "schema": CALENDAR_ALIGNMENT_SCHEMA,
            "owner": "Historian/ComparisonEngine",
            "alignment_id": alignment_id,
            "relation_id": item["relation_id"],
            "calendar_key": item["calendar_key"],
            "historical_calendar_date":
                item["historical_calendar_date"],
            "current_calendar_date":
                item["current_calendar_date"],
            "historical_snapshot_id":
                item["historical_snapshot_id"],
            "current_snapshot_id":
                item["current_snapshot_id"],
            "shared_coordinate_count":
                len(item["shared_coordinate_keys"]),
            "historical_only_coordinate_count":
                len(item["historical_only_coordinate_keys"]),
            "current_only_coordinate_count":
                len(item["current_only_coordinate_keys"]),
            "errors": errors,
            "authority": {
                "phase_shift_applied": False,
                "historical_lane_mutated": False,
                "live_lane_mutated": False,
                "gap_calculation_performed": False,
                "gap_velocity_performed": False,
                "morphology_comparison_performed": False,
            },
        }

    @staticmethod
    def _gap_calculation_item(row: Any) -> dict[str, Any]:
        item = dict(row)
        for key in (
            "coordinate_results_json",
            "numeric_coordinate_keys_json",
            "unresolved_coordinate_keys_json",
        ):
            item[key[:-5]] = _decode(item.pop(key), [])
        item["metadata"] = _decode(item.pop("metadata_json"), {})
        item["schema"] = GAP_CALCULATION_SCHEMA
        item["owner"] = "Historian/ComparisonEngine"
        return item

    def _calendar_alignment_by_id(
        self,
        alignment_id: str,
    ) -> dict[str, Any]:
        alignment_id = str(alignment_id or "").strip()
        with self.store.connect() as c:
            row = c.execute(
                """
                SELECT * FROM relational_calendar_alignments
                WHERE alignment_id=?
                """,
                (alignment_id,),
            ).fetchone()
        if row is None:
            raise KeyError(alignment_id)
        return self._calendar_alignment_item(row)

    @staticmethod
    def _gap_coordinate_map(
        snapshot: dict[str, Any],
    ) -> dict[str, dict[str, Any]]:
        result: dict[str, dict[str, Any]] = {}
        for raw in snapshot.get("coordinates") or []:
            node_key = str(raw.get("node_key") or "").strip()
            coordinate_key = str(
                raw.get("coordinate_key") or ""
            ).strip()
            if not node_key or not coordinate_key:
                continue
            result[node_key + "." + coordinate_key] = raw
        return result

    @staticmethod
    def _gap_numeric(value: Any) -> bool:
        if isinstance(value, bool):
            return False
        if not isinstance(value, (int, float)):
            return False
        return math.isfinite(float(value))

    @classmethod
    def _gap_coordinate_results(
        cls,
        historical: dict[str, Any],
        current: dict[str, Any],
    ) -> list[dict[str, Any]]:
        historical_map = cls._gap_coordinate_map(historical)
        current_map = cls._gap_coordinate_map(current)
        keys = sorted(set(historical_map) | set(current_map))
        results: list[dict[str, Any]] = []
        for key in keys:
            historical_coordinate = historical_map.get(key)
            current_coordinate = current_map.get(key)
            historical_value = (
                historical_coordinate.get("value")
                if historical_coordinate is not None
                else None
            )
            current_value = (
                current_coordinate.get("value")
                if current_coordinate is not None
                else None
            )
            historical_numeric = cls._gap_numeric(
                historical_value
            )
            current_numeric = cls._gap_numeric(current_value)

            if historical_coordinate is None:
                status = "HISTORICAL_COORDINATE_MISSING"
                gap = None
            elif current_coordinate is None:
                status = "CURRENT_COORDINATE_MISSING"
                gap = None
            elif historical_numeric and current_numeric:
                status = "NUMERIC_GAP"
                gap = float(current_value) - float(
                    historical_value
                )
                if gap == 0.0:
                    gap = 0.0
            elif (
                not historical_numeric
                and not current_numeric
            ):
                status = "BOTH_VALUES_UNAVAILABLE"
                gap = None
            elif not historical_numeric:
                status = "HISTORICAL_VALUE_UNAVAILABLE"
                gap = None
            else:
                status = "CURRENT_VALUE_UNAVAILABLE"
                gap = None

            results.append(
                {
                    "coordinate_key": key,
                    "historical_present":
                        historical_coordinate is not None,
                    "current_present":
                        current_coordinate is not None,
                    "historical_value": historical_value,
                    "current_value": current_value,
                    "gap": gap,
                    "status": status,
                    "historical_observability": (
                        historical_coordinate.get(
                            "observability"
                        )
                        if historical_coordinate is not None
                        else None
                    ),
                    "current_observability": (
                        current_coordinate.get("observability")
                        if current_coordinate is not None
                        else None
                    ),
                    "historical_status": (
                        historical_coordinate.get("status")
                        if historical_coordinate is not None
                        else None
                    ),
                    "current_status": (
                        current_coordinate.get("status")
                        if current_coordinate is not None
                        else None
                    ),
                }
            )
        return results

    @staticmethod
    def _gap_result_status(
        coordinate_results: list[dict[str, Any]],
    ) -> str:
        numeric_count = sum(
            1
            for item in coordinate_results
            if item.get("status") == "NUMERIC_GAP"
        )
        unresolved_count = (
            len(coordinate_results) - numeric_count
        )
        if numeric_count == 0:
            return "GAP_UNAVAILABLE"
        if unresolved_count:
            return "GAP_PARTIAL"
        return "GAP_COMPLETE"

    @staticmethod
    def _gap_fingerprint(
        *,
        relation_id: str,
        alignment: dict[str, Any],
        calculation_policy: str,
        coordinate_results: list[dict[str, Any]],
    ) -> str:
        payload = {
            "relation_id": relation_id,
            "alignment_id": alignment["alignment_id"],
            "alignment_fingerprint":
                alignment["alignment_fingerprint"],
            "calendar_key": alignment["calendar_key"],
            "historical_snapshot_id":
                alignment["historical_snapshot_id"],
            "current_snapshot_id":
                alignment["current_snapshot_id"],
            "historical_snapshot_sha256":
                alignment["historical_snapshot_sha256"],
            "current_snapshot_sha256":
                alignment["current_snapshot_sha256"],
            "calculation_policy": calculation_policy,
            "coordinate_results": coordinate_results,
        }
        return hashlib.sha256(
            _json(payload).encode("utf-8")
        ).hexdigest()

    def calculate_calendar_gap(
        self,
        *,
        relation_id: str,
        alignment_id: str,
        note: str = "",
        actor: str = "system",
    ) -> dict[str, Any]:
        relation_id = str(relation_id or "").strip()
        alignment_id = str(alignment_id or "").strip()
        if not relation_id or not alignment_id:
            raise ValueError(
                GAP_CALCULATION_ERROR
                + ": relation_id and alignment_id are required"
            )
        self.store.get_relation(relation_id)
        try:
            alignment = self._calendar_alignment_by_id(
                alignment_id
            )
        except KeyError as exc:
            raise ValueError(
                GAP_CALCULATION_ERROR
                + ": governed calendar alignment not found"
            ) from exc
        if alignment["relation_id"] != relation_id:
            raise ValueError(
                GAP_CALCULATION_ERROR
                + ": alignment belongs to another relation"
            )

        alignment_verification = (
            self.verify_calendar_alignment(alignment_id)
        )
        if not alignment_verification["ok"]:
            raise ValueError(
                GAP_CALCULATION_ERROR
                + ": calendar alignment verification failed"
            )

        historical = self.store.get_snapshot(
            alignment["historical_snapshot_id"]
        )
        current = self.store.get_snapshot(
            alignment["current_snapshot_id"]
        )
        coordinate_results = self._gap_coordinate_results(
            historical,
            current,
        )
        numeric_keys = [
            item["coordinate_key"]
            for item in coordinate_results
            if item["status"] == "NUMERIC_GAP"
        ]
        unresolved_keys = [
            item["coordinate_key"]
            for item in coordinate_results
            if item["status"] != "NUMERIC_GAP"
        ]
        status = self._gap_result_status(
            coordinate_results
        )
        calculation_policy = (
            "DIRECT_SAME_KEY_VALUE_SUBTRACTION"
        )
        gap_fingerprint = self._gap_fingerprint(
            relation_id=relation_id,
            alignment=alignment,
            calculation_policy=calculation_policy,
            coordinate_results=coordinate_results,
        )

        with self.store.connect() as c:
            existing = c.execute(
                """
                SELECT * FROM relational_gap_calculations
                WHERE alignment_id=?
                ORDER BY created_at ASC
                LIMIT 1
                """,
                (alignment_id,),
            ).fetchone()
            if existing is not None:
                item = self._gap_calculation_item(existing)
                verification = self.verify_gap_calculation(
                    item["gap_id"]
                )
                if (
                    not verification["ok"]
                    or item["gap_fingerprint"]
                    != gap_fingerprint
                ):
                    raise RuntimeError(
                        GAP_CALCULATION_ERROR
                        + ": existing gap readback verification failed"
                    )
                item["verification"] = verification
                item["deduplicated"] = True
                return item

            gap_id = "rel-calendar-gap-" + uuid.uuid4().hex
            metadata = {
                "source_cluster":
                    "C06 Historical Live Comparison",
                "source_capability": "CAP-082",
                "formula": "Gap(d) = C(d) - H(d)",
                "calendar_alignment_required": True,
                "alignment_id": alignment_id,
                "same_coordinate_key_only": True,
                "source_value_field": "value",
                "cross_architecture_conversion_applied": False,
                "historical_measurement_architecture":
                    alignment[
                        "historical_measurement_architecture"
                    ],
                "current_measurement_architecture":
                    alignment[
                        "current_measurement_architecture"
                    ],
                "partial_history_preserved": True,
                "unknown_or_missing_values_invented": False,
                "source_evidence_mutated": False,
                "historical_lane_mutated": False,
                "live_lane_mutated": False,
                "snapshot_values_recomputed": False,
                "creates_evidence": False,
                "outcome_fit_calibration_performed": False,
                "gap_velocity_performed": False,
                "gap_velocity_owner": "transaction 79",
                "morphology_comparison_performed": False,
                "morphology_comparison_owner": "transaction 80",
            }
            c.execute(
                """
                INSERT INTO relational_gap_calculations(
                    gap_id,relation_id,alignment_id,
                    alignment_fingerprint,calendar_key,
                    historical_calendar_date,current_calendar_date,
                    historical_snapshot_id,current_snapshot_id,
                    historical_snapshot_sha256,
                    current_snapshot_sha256,
                    historical_measurement_architecture,
                    current_measurement_architecture,
                    calculation_policy,coordinate_results_json,
                    numeric_coordinate_keys_json,
                    unresolved_coordinate_keys_json,status,
                    gap_fingerprint,note,metadata_json,created_at
                ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                """,
                (
                    gap_id,
                    relation_id,
                    alignment_id,
                    alignment["alignment_fingerprint"],
                    alignment["calendar_key"],
                    alignment["historical_calendar_date"],
                    alignment["current_calendar_date"],
                    alignment["historical_snapshot_id"],
                    alignment["current_snapshot_id"],
                    alignment["historical_snapshot_sha256"],
                    alignment["current_snapshot_sha256"],
                    alignment[
                        "historical_measurement_architecture"
                    ],
                    alignment[
                        "current_measurement_architecture"
                    ],
                    calculation_policy,
                    _json(coordinate_results),
                    _json(numeric_keys),
                    _json(unresolved_keys),
                    status,
                    gap_fingerprint,
                    str(note or "").strip()[:8000],
                    _json(metadata),
                    now(),
                ),
            )
            self.store._audit(
                c,
                relation_id,
                "HISTORIAN_CALENDAR_GAP_CALCULATED",
                "historian_calendar_gap",
                gap_id,
                actor=actor,
                payload={
                    "alignment_id": alignment_id,
                    "calendar_key": alignment[
                        "calendar_key"
                    ],
                    "numeric_coordinate_count":
                        len(numeric_keys),
                    "unresolved_coordinate_count":
                        len(unresolved_keys),
                    "gap_velocity_performed": False,
                    "morphology_comparison_performed": False,
                },
            )
            row = c.execute(
                """
                SELECT * FROM relational_gap_calculations
                WHERE gap_id=?
                """,
                (gap_id,),
            ).fetchone()

        item = self._gap_calculation_item(row)
        verification = self.verify_gap_calculation(gap_id)
        if not verification["ok"]:
            raise RuntimeError(
                GAP_CALCULATION_ERROR
                + ": gap readback verification failed"
            )
        item["verification"] = verification
        item["deduplicated"] = False
        return item

    def list_gap_calculations(
        self,
        relation_id: str,
        *,
        alignment_id: str | None = None,
        limit: int = 200,
    ) -> list[dict[str, Any]]:
        self.store.get_relation(relation_id)
        where = ["relation_id=?"]
        args: list[Any] = [str(relation_id).strip()]
        if alignment_id:
            where.append("alignment_id=?")
            args.append(str(alignment_id).strip())
        args.append(max(1, min(1000, int(limit))))
        with self.store.connect() as c:
            rows = c.execute(
                f"""
                SELECT * FROM relational_gap_calculations
                WHERE {" AND ".join(where)}
                ORDER BY current_calendar_date DESC,
                         historical_calendar_date DESC,created_at DESC
                LIMIT ?
                """,
                tuple(args),
            ).fetchall()
        return [
            self._gap_calculation_item(row)
            for row in rows
        ]

    def verify_gap_calculation(
        self,
        gap_id: str,
    ) -> dict[str, Any]:
        gap_id = str(gap_id or "").strip()
        with self.store.connect() as c:
            row = c.execute(
                """
                SELECT * FROM relational_gap_calculations
                WHERE gap_id=?
                """,
                (gap_id,),
            ).fetchone()
        if row is None:
            return {
                "ok": False,
                "schema": GAP_CALCULATION_SCHEMA,
                "errors": ["missing_gap_calculation"],
            }

        item = self._gap_calculation_item(row)
        errors: list[str] = []
        try:
            alignment = self._calendar_alignment_by_id(
                item["alignment_id"]
            )
        except KeyError:
            return {
                "ok": False,
                "schema": GAP_CALCULATION_SCHEMA,
                "gap_id": gap_id,
                "errors": ["calendar_alignment_missing"],
            }

        alignment_verification = (
            self.verify_calendar_alignment(
                item["alignment_id"]
            )
        )
        if not alignment_verification["ok"]:
            errors.append("calendar_alignment_invalid")
        if alignment["relation_id"] != item["relation_id"]:
            errors.append("alignment_relation_mismatch")
        if (
            alignment["alignment_fingerprint"]
            != item["alignment_fingerprint"]
        ):
            errors.append("alignment_fingerprint_mismatch")
        for key in (
            "calendar_key",
            "historical_calendar_date",
            "current_calendar_date",
            "historical_snapshot_id",
            "current_snapshot_id",
            "historical_snapshot_sha256",
            "current_snapshot_sha256",
            "historical_measurement_architecture",
            "current_measurement_architecture",
        ):
            if alignment[key] != item[key]:
                errors.append(key + "_mismatch")

        try:
            historical = self.store.get_snapshot(
                item["historical_snapshot_id"]
            )
            current = self.store.get_snapshot(
                item["current_snapshot_id"]
            )
        except KeyError:
            return {
                "ok": False,
                "schema": GAP_CALCULATION_SCHEMA,
                "gap_id": gap_id,
                "errors": errors + ["gap_snapshot_missing"],
            }

        if (
            self._snapshot_alignment_sha256(historical)
            != item["historical_snapshot_sha256"]
        ):
            errors.append("historical_snapshot_hash_mismatch")
        if (
            self._snapshot_alignment_sha256(current)
            != item["current_snapshot_sha256"]
        ):
            errors.append("current_snapshot_hash_mismatch")

        expected_results = self._gap_coordinate_results(
            historical,
            current,
        )
        expected_numeric_keys = [
            result["coordinate_key"]
            for result in expected_results
            if result["status"] == "NUMERIC_GAP"
        ]
        expected_unresolved_keys = [
            result["coordinate_key"]
            for result in expected_results
            if result["status"] != "NUMERIC_GAP"
        ]
        if item["coordinate_results"] != expected_results:
            errors.append("coordinate_results_mismatch")
        if (
            item["numeric_coordinate_keys"]
            != expected_numeric_keys
        ):
            errors.append("numeric_coordinate_keys_mismatch")
        if (
            item["unresolved_coordinate_keys"]
            != expected_unresolved_keys
        ):
            errors.append("unresolved_coordinate_keys_mismatch")
        expected_status = self._gap_result_status(
            expected_results
        )
        if item["status"] != expected_status:
            errors.append("gap_status_mismatch")
        if (
            item["calculation_policy"]
            != "DIRECT_SAME_KEY_VALUE_SUBTRACTION"
        ):
            errors.append("calculation_policy_mismatch")

        expected_fingerprint = self._gap_fingerprint(
            relation_id=item["relation_id"],
            alignment=alignment,
            calculation_policy=(
                "DIRECT_SAME_KEY_VALUE_SUBTRACTION"
            ),
            coordinate_results=expected_results,
        )
        if item["gap_fingerprint"] != expected_fingerprint:
            errors.append("gap_fingerprint_mismatch")

        metadata = item.get("metadata") or {}
        if (
            metadata.get("formula")
            != "Gap(d) = C(d) - H(d)"
            or metadata.get(
                "calendar_alignment_required"
            ) is not True
            or metadata.get(
                "same_coordinate_key_only"
            ) is not True
            or metadata.get("source_value_field") != "value"
            or metadata.get(
                "cross_architecture_conversion_applied"
            ) is not False
            or metadata.get(
                "unknown_or_missing_values_invented"
            ) is not False
            or metadata.get("source_evidence_mutated")
            is not False
            or metadata.get("historical_lane_mutated")
            is not False
            or metadata.get("live_lane_mutated") is not False
            or metadata.get("snapshot_values_recomputed")
            is not False
            or metadata.get("creates_evidence") is not False
            or metadata.get(
                "outcome_fit_calibration_performed"
            ) is not False
            or metadata.get("gap_velocity_performed")
            is not False
            or metadata.get(
                "morphology_comparison_performed"
            ) is not False
        ):
            errors.append("gap_authority_boundary_mismatch")

        return {
            "ok": not errors,
            "schema": GAP_CALCULATION_SCHEMA,
            "owner": "Historian/ComparisonEngine",
            "gap_id": gap_id,
            "relation_id": item["relation_id"],
            "alignment_id": item["alignment_id"],
            "calendar_key": item["calendar_key"],
            "status": item["status"],
            "numeric_coordinate_count":
                len(item["numeric_coordinate_keys"]),
            "unresolved_coordinate_count":
                len(item["unresolved_coordinate_keys"]),
            "errors": errors,
            "authority": {
                "formula": "Gap(d) = C(d) - H(d)",
                "cross_architecture_conversion_applied": False,
                "source_evidence_mutated": False,
                "historical_lane_mutated": False,
                "live_lane_mutated": False,
                "gap_velocity_performed": False,
                "morphology_comparison_performed": False,
            },
        }

    @staticmethod
    def _gap_velocity_item(row: Any) -> dict[str, Any]:
        item = dict(row)
        for key in (
            "coordinate_results_json",
            "numeric_coordinate_keys_json",
            "unresolved_coordinate_keys_json",
        ):
            item[key[:-5]] = _decode(item.pop(key), [])
        item["metadata"] = _decode(item.pop("metadata_json"), {})
        item["schema"] = GAP_VELOCITY_SCHEMA
        item["owner"] = "Historian/ComparisonEngine"
        return item

    def _gap_calculation_by_id(
        self,
        gap_id: str,
    ) -> dict[str, Any]:
        gap_id = str(gap_id or "").strip()
        with self.store.connect() as c:
            row = c.execute(
                """
                SELECT * FROM relational_gap_calculations
                WHERE gap_id=?
                """,
                (gap_id,),
            ).fetchone()
        if row is None:
            raise KeyError(gap_id)
        return self._gap_calculation_item(row)

    @staticmethod
    def _gap_result_map(
        gap: dict[str, Any],
    ) -> dict[str, dict[str, Any]]:
        return {
            str(item.get("coordinate_key") or ""): item
            for item in gap.get("coordinate_results") or []
            if str(item.get("coordinate_key") or "").strip()
        }

    @classmethod
    def _gap_velocity_results(
        cls,
        prior_gap: dict[str, Any],
        later_gap: dict[str, Any],
    ) -> list[dict[str, Any]]:
        prior_map = cls._gap_result_map(prior_gap)
        later_map = cls._gap_result_map(later_gap)
        keys = sorted(set(prior_map) | set(later_map))
        results: list[dict[str, Any]] = []
        for key in keys:
            prior = prior_map.get(key)
            later = later_map.get(key)
            if prior is None:
                status = "PRIOR_GAP_COORDINATE_MISSING"
            elif later is None:
                status = "LATER_GAP_COORDINATE_MISSING"
            elif (
                prior.get("status") == "NUMERIC_GAP"
                and later.get("status") == "NUMERIC_GAP"
                and cls._gap_numeric(prior.get("gap"))
                and cls._gap_numeric(later.get("gap"))
                and cls._gap_numeric(prior.get("historical_value"))
                and cls._gap_numeric(later.get("historical_value"))
                and cls._gap_numeric(prior.get("current_value"))
                and cls._gap_numeric(later.get("current_value"))
            ):
                status = "NUMERIC_GAP_VELOCITY"
            elif (
                prior.get("status") != "NUMERIC_GAP"
                and later.get("status") != "NUMERIC_GAP"
            ):
                status = "BOTH_GAPS_UNAVAILABLE"
            elif prior.get("status") != "NUMERIC_GAP":
                status = "PRIOR_GAP_UNAVAILABLE"
            else:
                status = "LATER_GAP_UNAVAILABLE"

            delta_historical = None
            delta_current = None
            velocity = None
            prior_gap_value = (
                prior.get("gap") if prior is not None else None
            )
            later_gap_value = (
                later.get("gap") if later is not None else None
            )
            if status == "NUMERIC_GAP_VELOCITY":
                delta_historical = (
                    float(later["historical_value"])
                    - float(prior["historical_value"])
                )
                delta_current = (
                    float(later["current_value"])
                    - float(prior["current_value"])
                )
                velocity = delta_current - delta_historical
                gap_difference = (
                    float(later_gap_value)
                    - float(prior_gap_value)
                )
                if abs(velocity - gap_difference) > 1e-9:
                    raise RuntimeError(
                        GAP_VELOCITY_ERROR
                        + ": gap velocity arithmetic identity failed"
                    )
                if velocity == 0.0:
                    velocity = 0.0
                if delta_current == 0.0:
                    delta_current = 0.0
                if delta_historical == 0.0:
                    delta_historical = 0.0

            results.append(
                {
                    "coordinate_key": key,
                    "prior_gap_present": prior is not None,
                    "later_gap_present": later is not None,
                    "prior_gap": prior_gap_value,
                    "later_gap": later_gap_value,
                    "delta_historical": delta_historical,
                    "delta_current": delta_current,
                    "gap_velocity": velocity,
                    "status": status,
                    "prior_gap_status": (
                        prior.get("status")
                        if prior is not None else None
                    ),
                    "later_gap_status": (
                        later.get("status")
                        if later is not None else None
                    ),
                }
            )
        return results

    @staticmethod
    def _gap_velocity_status(
        coordinate_results: list[dict[str, Any]],
    ) -> str:
        numeric_count = sum(
            1
            for item in coordinate_results
            if item.get("status") == "NUMERIC_GAP_VELOCITY"
        )
        unresolved_count = len(coordinate_results) - numeric_count
        if numeric_count == 0:
            return "GAP_VELOCITY_UNAVAILABLE"
        if unresolved_count:
            return "GAP_VELOCITY_PARTIAL"
        return "GAP_VELOCITY_COMPLETE"

    @staticmethod
    def _gap_velocity_fingerprint(
        *,
        relation_id: str,
        prior_gap: dict[str, Any],
        later_gap: dict[str, Any],
        calculation_policy: str,
        coordinate_results: list[dict[str, Any]],
    ) -> str:
        payload = {
            "relation_id": relation_id,
            "prior_gap_id": prior_gap["gap_id"],
            "later_gap_id": later_gap["gap_id"],
            "prior_gap_fingerprint":
                prior_gap["gap_fingerprint"],
            "later_gap_fingerprint":
                later_gap["gap_fingerprint"],
            "prior_alignment_id":
                prior_gap["alignment_id"],
            "later_alignment_id":
                later_gap["alignment_id"],
            "calculation_policy": calculation_policy,
            "coordinate_results": coordinate_results,
        }
        return hashlib.sha256(
            _json(payload).encode("utf-8")
        ).hexdigest()

    def calculate_gap_velocity(
        self,
        *,
        relation_id: str,
        prior_gap_id: str,
        later_gap_id: str,
        note: str = "",
        actor: str = "system",
    ) -> dict[str, Any]:
        relation_id = str(relation_id or "").strip()
        prior_gap_id = str(prior_gap_id or "").strip()
        later_gap_id = str(later_gap_id or "").strip()
        if (
            not relation_id
            or not prior_gap_id
            or not later_gap_id
        ):
            raise ValueError(
                GAP_VELOCITY_ERROR
                + ": relation_id and both gap ids are required"
            )
        if prior_gap_id == later_gap_id:
            raise ValueError(
                GAP_VELOCITY_ERROR
                + ": prior and later gaps must be distinct"
            )
        self.store.get_relation(relation_id)
        try:
            prior_gap = self._gap_calculation_by_id(
                prior_gap_id
            )
            later_gap = self._gap_calculation_by_id(
                later_gap_id
            )
        except KeyError as exc:
            raise ValueError(
                GAP_VELOCITY_ERROR
                + ": governed gap calculation not found"
            ) from exc
        for label, gap in (
            ("prior", prior_gap),
            ("later", later_gap),
        ):
            if gap["relation_id"] != relation_id:
                raise ValueError(
                    GAP_VELOCITY_ERROR
                    + f": {label} gap belongs to another relation"
                )
            verification = self.verify_gap_calculation(
                gap["gap_id"]
            )
            if not verification["ok"]:
                raise ValueError(
                    GAP_VELOCITY_ERROR
                    + f": {label} gap verification failed"
                )

        prior_historical_date = self._calendar_date(
            prior_gap["historical_calendar_date"],
            "prior historical date",
        )
        later_historical_date = self._calendar_date(
            later_gap["historical_calendar_date"],
            "later historical date",
        )
        prior_current_date = self._calendar_date(
            prior_gap["current_calendar_date"],
            "prior current date",
        )
        later_current_date = self._calendar_date(
            later_gap["current_calendar_date"],
            "later current date",
        )
        if (
            later_historical_date <= prior_historical_date
            or later_current_date <= prior_current_date
        ):
            raise ValueError(
                GAP_VELOCITY_ERROR
                + ": later gap must be later in both historical and current lanes"
            )

        if (
            prior_gap["historical_measurement_architecture"]
            != later_gap["historical_measurement_architecture"]
        ):
            raise ValueError(
                GAP_VELOCITY_ERROR
                + ": historical lane measurement architecture changed"
            )
        if (
            prior_gap["current_measurement_architecture"]
            != later_gap["current_measurement_architecture"]
        ):
            raise ValueError(
                GAP_VELOCITY_ERROR
                + ": current lane measurement architecture changed"
            )

        coordinate_results = self._gap_velocity_results(
            prior_gap,
            later_gap,
        )
        numeric_keys = [
            item["coordinate_key"]
            for item in coordinate_results
            if item["status"] == "NUMERIC_GAP_VELOCITY"
        ]
        unresolved_keys = [
            item["coordinate_key"]
            for item in coordinate_results
            if item["status"] != "NUMERIC_GAP_VELOCITY"
        ]
        status = self._gap_velocity_status(
            coordinate_results
        )
        calculation_policy = (
            "DELTA_CURRENT_MINUS_DELTA_HISTORICAL"
        )
        velocity_fingerprint = self._gap_velocity_fingerprint(
            relation_id=relation_id,
            prior_gap=prior_gap,
            later_gap=later_gap,
            calculation_policy=calculation_policy,
            coordinate_results=coordinate_results,
        )
        historical_span_days = (
            later_historical_date - prior_historical_date
        ).days
        current_span_days = (
            later_current_date - prior_current_date
        ).days

        with self.store.connect() as c:
            existing = c.execute(
                """
                SELECT * FROM relational_gap_velocities
                WHERE prior_gap_id=? AND later_gap_id=?
                ORDER BY created_at ASC
                LIMIT 1
                """,
                (prior_gap_id, later_gap_id),
            ).fetchone()
            if existing is not None:
                item = self._gap_velocity_item(existing)
                verification = self.verify_gap_velocity(
                    item["velocity_id"]
                )
                if (
                    not verification["ok"]
                    or item["velocity_fingerprint"]
                    != velocity_fingerprint
                ):
                    raise RuntimeError(
                        GAP_VELOCITY_ERROR
                        + ": existing velocity readback verification failed"
                    )
                item["verification"] = verification
                item["deduplicated"] = True
                return item

            velocity_id = (
                "rel-gap-velocity-" + uuid.uuid4().hex
            )
            metadata = {
                "source_cluster":
                    "C06 Historical Live Comparison",
                "source_capability": "CAP-083",
                "formula":
                    "GapVelocity(d) = ΔC(d) - ΔH(d)",
                "equivalent_gap_difference":
                    "Gap(later) - Gap(prior)",
                "normalization_per_day_applied": False,
                "historical_span_days":
                    historical_span_days,
                "current_span_days": current_span_days,
                "requires_two_verified_gap_records": True,
                "chronology_required_in_both_lanes": True,
                "same_coordinate_key_only": True,
                "historical_lane_architecture_stable":
                    True,
                "current_lane_architecture_stable": True,
                "cross_era_architecture_conversion_applied":
                    False,
                "partial_history_preserved": True,
                "unknown_or_missing_values_invented": False,
                "source_evidence_mutated": False,
                "historical_lane_mutated": False,
                "live_lane_mutated": False,
                "gap_records_mutated": False,
                "creates_evidence": False,
                "outcome_fit_calibration_performed": False,
                "morphology_comparison_performed": False,
                "morphology_comparison_owner":
                    "transaction 80",
            }
            c.execute(
                """
                INSERT INTO relational_gap_velocities(
                    velocity_id,relation_id,prior_gap_id,later_gap_id,
                    prior_gap_fingerprint,later_gap_fingerprint,
                    prior_alignment_id,later_alignment_id,
                    prior_historical_calendar_date,
                    later_historical_calendar_date,
                    prior_current_calendar_date,
                    later_current_calendar_date,
                    historical_measurement_architecture,
                    current_measurement_architecture,
                    calculation_policy,coordinate_results_json,
                    numeric_coordinate_keys_json,
                    unresolved_coordinate_keys_json,status,
                    velocity_fingerprint,note,metadata_json,created_at
                ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                """,
                (
                    velocity_id,
                    relation_id,
                    prior_gap_id,
                    later_gap_id,
                    prior_gap["gap_fingerprint"],
                    later_gap["gap_fingerprint"],
                    prior_gap["alignment_id"],
                    later_gap["alignment_id"],
                    prior_gap["historical_calendar_date"],
                    later_gap["historical_calendar_date"],
                    prior_gap["current_calendar_date"],
                    later_gap["current_calendar_date"],
                    prior_gap[
                        "historical_measurement_architecture"
                    ],
                    prior_gap[
                        "current_measurement_architecture"
                    ],
                    calculation_policy,
                    _json(coordinate_results),
                    _json(numeric_keys),
                    _json(unresolved_keys),
                    status,
                    velocity_fingerprint,
                    str(note or "").strip()[:8000],
                    _json(metadata),
                    now(),
                ),
            )
            self.store._audit(
                c,
                relation_id,
                "HISTORIAN_GAP_VELOCITY_CALCULATED",
                "historian_gap_velocity",
                velocity_id,
                actor=actor,
                payload={
                    "prior_gap_id": prior_gap_id,
                    "later_gap_id": later_gap_id,
                    "numeric_coordinate_count":
                        len(numeric_keys),
                    "unresolved_coordinate_count":
                        len(unresolved_keys),
                    "normalization_per_day_applied": False,
                    "morphology_comparison_performed": False,
                },
            )
            row = c.execute(
                """
                SELECT * FROM relational_gap_velocities
                WHERE velocity_id=?
                """,
                (velocity_id,),
            ).fetchone()

        item = self._gap_velocity_item(row)
        verification = self.verify_gap_velocity(
            velocity_id
        )
        if not verification["ok"]:
            raise RuntimeError(
                GAP_VELOCITY_ERROR
                + ": velocity readback verification failed"
            )
        item["verification"] = verification
        item["deduplicated"] = False
        return item

    def list_gap_velocities(
        self,
        relation_id: str,
        *,
        prior_gap_id: str | None = None,
        later_gap_id: str | None = None,
        limit: int = 200,
    ) -> list[dict[str, Any]]:
        self.store.get_relation(relation_id)
        where = ["relation_id=?"]
        args: list[Any] = [str(relation_id).strip()]
        if prior_gap_id:
            where.append("prior_gap_id=?")
            args.append(str(prior_gap_id).strip())
        if later_gap_id:
            where.append("later_gap_id=?")
            args.append(str(later_gap_id).strip())
        args.append(max(1, min(1000, int(limit))))
        with self.store.connect() as c:
            rows = c.execute(
                f"""
                SELECT * FROM relational_gap_velocities
                WHERE {" AND ".join(where)}
                ORDER BY later_current_calendar_date DESC,
                         prior_current_calendar_date DESC,
                         created_at DESC
                LIMIT ?
                """,
                tuple(args),
            ).fetchall()
        return [
            self._gap_velocity_item(row)
            for row in rows
        ]

    def verify_gap_velocity(
        self,
        velocity_id: str,
    ) -> dict[str, Any]:
        velocity_id = str(velocity_id or "").strip()
        with self.store.connect() as c:
            row = c.execute(
                """
                SELECT * FROM relational_gap_velocities
                WHERE velocity_id=?
                """,
                (velocity_id,),
            ).fetchone()
        if row is None:
            return {
                "ok": False,
                "schema": GAP_VELOCITY_SCHEMA,
                "errors": ["missing_gap_velocity"],
            }

        item = self._gap_velocity_item(row)
        errors: list[str] = []
        try:
            prior_gap = self._gap_calculation_by_id(
                item["prior_gap_id"]
            )
            later_gap = self._gap_calculation_by_id(
                item["later_gap_id"]
            )
        except KeyError:
            return {
                "ok": False,
                "schema": GAP_VELOCITY_SCHEMA,
                "velocity_id": velocity_id,
                "errors": ["source_gap_missing"],
            }

        prior_verification = self.verify_gap_calculation(
            item["prior_gap_id"]
        )
        later_verification = self.verify_gap_calculation(
            item["later_gap_id"]
        )
        if not prior_verification["ok"]:
            errors.append("prior_gap_invalid")
        if not later_verification["ok"]:
            errors.append("later_gap_invalid")
        if prior_gap["relation_id"] != item["relation_id"]:
            errors.append("prior_gap_relation_mismatch")
        if later_gap["relation_id"] != item["relation_id"]:
            errors.append("later_gap_relation_mismatch")

        identity_pairs = (
            (
                "prior_gap_fingerprint",
                prior_gap["gap_fingerprint"],
            ),
            (
                "later_gap_fingerprint",
                later_gap["gap_fingerprint"],
            ),
            (
                "prior_alignment_id",
                prior_gap["alignment_id"],
            ),
            (
                "later_alignment_id",
                later_gap["alignment_id"],
            ),
            (
                "prior_historical_calendar_date",
                prior_gap["historical_calendar_date"],
            ),
            (
                "later_historical_calendar_date",
                later_gap["historical_calendar_date"],
            ),
            (
                "prior_current_calendar_date",
                prior_gap["current_calendar_date"],
            ),
            (
                "later_current_calendar_date",
                later_gap["current_calendar_date"],
            ),
        )
        for field, expected in identity_pairs:
            if item[field] != expected:
                errors.append(field + "_mismatch")

        if (
            prior_gap["historical_measurement_architecture"]
            != later_gap["historical_measurement_architecture"]
            or item["historical_measurement_architecture"]
            != prior_gap["historical_measurement_architecture"]
        ):
            errors.append(
                "historical_measurement_architecture_mismatch"
            )
        if (
            prior_gap["current_measurement_architecture"]
            != later_gap["current_measurement_architecture"]
            or item["current_measurement_architecture"]
            != prior_gap["current_measurement_architecture"]
        ):
            errors.append(
                "current_measurement_architecture_mismatch"
            )

        try:
            prior_historical_date = self._calendar_date(
                prior_gap["historical_calendar_date"],
                "prior historical date",
            )
            later_historical_date = self._calendar_date(
                later_gap["historical_calendar_date"],
                "later historical date",
            )
            prior_current_date = self._calendar_date(
                prior_gap["current_calendar_date"],
                "prior current date",
            )
            later_current_date = self._calendar_date(
                later_gap["current_calendar_date"],
                "later current date",
            )
            if (
                later_historical_date <= prior_historical_date
                or later_current_date <= prior_current_date
            ):
                errors.append("gap_velocity_chronology_mismatch")
        except ValueError:
            errors.append("gap_velocity_date_invalid")

        expected_results = self._gap_velocity_results(
            prior_gap,
            later_gap,
        )
        expected_numeric_keys = [
            result["coordinate_key"]
            for result in expected_results
            if result["status"] == "NUMERIC_GAP_VELOCITY"
        ]
        expected_unresolved_keys = [
            result["coordinate_key"]
            for result in expected_results
            if result["status"] != "NUMERIC_GAP_VELOCITY"
        ]
        if item["coordinate_results"] != expected_results:
            errors.append("coordinate_results_mismatch")
        if item["numeric_coordinate_keys"] != expected_numeric_keys:
            errors.append("numeric_coordinate_keys_mismatch")
        if (
            item["unresolved_coordinate_keys"]
            != expected_unresolved_keys
        ):
            errors.append("unresolved_coordinate_keys_mismatch")
        expected_status = self._gap_velocity_status(
            expected_results
        )
        if item["status"] != expected_status:
            errors.append("gap_velocity_status_mismatch")
        if (
            item["calculation_policy"]
            != "DELTA_CURRENT_MINUS_DELTA_HISTORICAL"
        ):
            errors.append("calculation_policy_mismatch")

        expected_fingerprint = self._gap_velocity_fingerprint(
            relation_id=item["relation_id"],
            prior_gap=prior_gap,
            later_gap=later_gap,
            calculation_policy=(
                "DELTA_CURRENT_MINUS_DELTA_HISTORICAL"
            ),
            coordinate_results=expected_results,
        )
        if (
            item["velocity_fingerprint"]
            != expected_fingerprint
        ):
            errors.append("velocity_fingerprint_mismatch")

        metadata = item.get("metadata") or {}
        if (
            metadata.get("historical_span_days")
            != (
                later_historical_date
                - prior_historical_date
            ).days
            or metadata.get("current_span_days")
            != (
                later_current_date
                - prior_current_date
            ).days
            or metadata.get(
                "historical_lane_architecture_stable"
            ) is not True
            or metadata.get(
                "current_lane_architecture_stable"
            ) is not True
        ):
            errors.append("gap_velocity_interval_metadata_mismatch")
        if (
            metadata.get("formula")
            != "GapVelocity(d) = ΔC(d) - ΔH(d)"
            or metadata.get(
                "equivalent_gap_difference"
            ) != "Gap(later) - Gap(prior)"
            or metadata.get(
                "normalization_per_day_applied"
            ) is not False
            or metadata.get(
                "requires_two_verified_gap_records"
            ) is not True
            or metadata.get(
                "chronology_required_in_both_lanes"
            ) is not True
            or metadata.get(
                "same_coordinate_key_only"
            ) is not True
            or metadata.get(
                "cross_era_architecture_conversion_applied"
            ) is not False
            or metadata.get(
                "unknown_or_missing_values_invented"
            ) is not False
            or metadata.get("source_evidence_mutated")
            is not False
            or metadata.get("historical_lane_mutated")
            is not False
            or metadata.get("live_lane_mutated") is not False
            or metadata.get("gap_records_mutated") is not False
            or metadata.get("creates_evidence") is not False
            or metadata.get(
                "outcome_fit_calibration_performed"
            ) is not False
            or metadata.get(
                "morphology_comparison_performed"
            ) is not False
        ):
            errors.append("gap_velocity_authority_boundary_mismatch")

        return {
            "ok": not errors,
            "schema": GAP_VELOCITY_SCHEMA,
            "owner": "Historian/ComparisonEngine",
            "velocity_id": velocity_id,
            "relation_id": item["relation_id"],
            "prior_gap_id": item["prior_gap_id"],
            "later_gap_id": item["later_gap_id"],
            "status": item["status"],
            "numeric_coordinate_count":
                len(item["numeric_coordinate_keys"]),
            "unresolved_coordinate_count":
                len(item["unresolved_coordinate_keys"]),
            "errors": errors,
            "authority": {
                "formula":
                    "GapVelocity(d) = ΔC(d) - ΔH(d)",
                "normalization_per_day_applied": False,
                "source_evidence_mutated": False,
                "historical_lane_mutated": False,
                "live_lane_mutated": False,
                "morphology_comparison_performed": False,
            },
        }

    @staticmethod
    def _morphology_item(row: Any) -> dict[str, Any]:
        item = dict(row)
        for key in (
            "historical_state_features_json",
            "current_state_features_json",
            "historical_event_features_json",
            "current_event_features_json",
            "state_comparison_json",
            "event_comparison_json",
            "historical_state_summary_json",
            "current_state_summary_json",
            "historical_event_summary_json",
            "current_event_summary_json",
        ):
            item[key[:-5]] = _decode(
                item.pop(key),
                [] if "features" in key else {},
            )
        item["metadata"] = _decode(
            item.pop("metadata_json"),
            {},
        )
        item["schema"] = MORPHOLOGY_COMPARISON_SCHEMA
        item["owner"] = "Historian/PatternEngine"
        return item

    @staticmethod
    def _morphology_value_kind(value: Any) -> str:
        if value is None:
            return "unavailable"
        if (
            not isinstance(value, bool)
            and isinstance(value, (int, float))
            and math.isfinite(float(value))
        ):
            return "numeric"
        return "non_numeric"

    @classmethod
    def _morphology_state_pattern(
        cls,
        snapshot: dict[str, Any],
    ) -> tuple[list[str], dict[str, Any]]:
        features: set[str] = set()
        node_keys: set[str] = set()
        coordinate_keys: set[str] = set()
        value_kinds: Counter[str] = Counter()
        observability_counts: Counter[str] = Counter()
        status_counts: Counter[str] = Counter()
        source_type_counts: Counter[str] = Counter()
        ratchet_counts: Counter[str] = Counter()
        floor_defined_count = 0
        upper_defined_count = 0

        for raw in snapshot.get("coordinates") or []:
            node_key = str(raw.get("node_key") or "").strip()
            coordinate_key = str(
                raw.get("coordinate_key") or ""
            ).strip()
            if not node_key or not coordinate_key:
                continue
            key = node_key + "." + coordinate_key
            node_keys.add(node_key)
            coordinate_keys.add(key)
            features.add("coordinate:" + key)

            kind = cls._morphology_value_kind(
                raw.get("value")
            )
            value_kinds[kind] += 1
            features.add(
                "value_kind:" + key + "=" + kind
            )

            for field, counts in (
                ("observability", observability_counts),
                ("status", status_counts),
                ("source_type", source_type_counts),
                ("ratchet_status", ratchet_counts),
            ):
                value = str(
                    raw.get(field) or ""
                ).strip().lower()
                if not value:
                    continue
                counts[value] += 1
                features.add(
                    field + ":" + key + "=" + value
                )

            gate_state = str(
                raw.get("gate_state") or ""
            ).strip().lower()
            if gate_state:
                features.add(
                    "gate_state:" + key + "=" + gate_state
                )

            if raw.get("floor_value") is not None:
                floor_defined_count += 1
                features.add(
                    "floor_defined:" + key
                )
            if raw.get("upper_value") is not None:
                upper_defined_count += 1
                features.add(
                    "upper_defined:" + key
                )

        summary = {
            "snapshot_id": snapshot.get("snapshot_id"),
            "model_epoch": snapshot.get("model_epoch"),
            "measurement_architecture":
                snapshot.get("measurement_architecture"),
            "coordinate_count": len(coordinate_keys),
            "node_count": len(node_keys),
            "value_kind_counts": dict(
                sorted(value_kinds.items())
            ),
            "observability_counts": dict(
                sorted(observability_counts.items())
            ),
            "status_counts": dict(
                sorted(status_counts.items())
            ),
            "source_type_counts": dict(
                sorted(source_type_counts.items())
            ),
            "ratchet_status_counts": dict(
                sorted(ratchet_counts.items())
            ),
            "floor_defined_count": floor_defined_count,
            "upper_defined_count": upper_defined_count,
            "numeric_magnitudes_included": False,
        }
        return sorted(features), summary

    @staticmethod
    def _morphology_at_or_before(
        value: Any,
        cutoff: str,
    ) -> bool:
        def parse(raw: Any) -> datetime.datetime:
            text = str(raw or "").strip()
            if text.endswith(("Z", "z")):
                text = text[:-1] + "+00:00"
            parsed = datetime.datetime.fromisoformat(text)
            if (
                parsed.tzinfo is None
                or parsed.utcoffset() is None
            ):
                raise ValueError(
                    MORPHOLOGY_COMPARISON_ERROR
                    + ": morphology knowledge timestamps must be timezone-aware"
                )
            return parsed.astimezone(
                datetime.timezone.utc
            )

        try:
            return parse(value) <= parse(cutoff)
        except (TypeError, ValueError) as exc:
            if (
                isinstance(exc, ValueError)
                and str(exc).startswith(
                    MORPHOLOGY_COMPARISON_ERROR
                )
            ):
                raise
            raise ValueError(
                MORPHOLOGY_COMPARISON_ERROR
                + ": invalid morphology knowledge timestamp"
            ) from exc

    def _morphology_event_manifest(
        self,
        *,
        relation_id: str,
        calendar_date: str,
        knowledge_cutoff: str,
    ) -> dict[str, Any]:
        with self.store.connect() as c:
            events = c.execute(
                """
                SELECT * FROM evidence_events
                WHERE relation_id=?
                  AND substr(event_time,1,10)=?
                  AND ingested_at<=?
                ORDER BY event_time,ingest_sequence,event_id
                """,
                (
                    relation_id,
                    calendar_date,
                    knowledge_cutoff,
                ),
            ).fetchall()
            actions = c.execute(
                """
                SELECT a.*
                FROM action_observations a
                JOIN evidence_events e
                  ON e.event_id=a.event_id
                WHERE a.relation_id=?
                  AND substr(e.event_time,1,10)=?
                  AND e.ingested_at<=?
                  AND a.created_at<=?
                ORDER BY a.created_at,a.action_id
                """,
                (
                    relation_id,
                    calendar_date,
                    knowledge_cutoff,
                    knowledge_cutoff,
                ),
            ).fetchall()
            annotation_rows = c.execute(
                """
                SELECT *
                FROM relational_episode_annotations
                WHERE relation_id=? AND created_at<=?
                ORDER BY episode_id,version,created_at
                """,
                (relation_id, knowledge_cutoff),
            ).fetchall()

        eligible_events = [
            row
            for row in events
            if self._morphology_at_or_before(
                row["ingested_at"],
                knowledge_cutoff,
            )
            and self._morphology_at_or_before(
                row["available_to_engine_at"],
                knowledge_cutoff,
            )
        ]
        eligible_event_ids = {
            str(row["event_id"])
            for row in eligible_events
        }

        event_items: list[dict[str, Any]] = []
        episode_ids: set[str] = set()
        for row in eligible_events:
            episode_id = str(
                row["episode_id"] or row["event_id"]
            )
            episode_ids.add(episode_id)
            event_items.append(
                {
                    "event_id": str(row["event_id"]),
                    "source_kind": str(row["source_kind"]),
                    "source_ref": str(row["source_ref"]),
                    "source_revision_id":
                        str(row["source_revision_id"]),
                    "evidence_unit_id":
                        str(row["evidence_unit_id"]),
                    "episode_id": episode_id,
                    "event_origin": str(row["event_origin"]),
                    "source_tier": str(row["source_tier"]),
                    "runtime_eligible":
                        bool(row["runtime_eligible"]),
                    "modality": str(row["modality"]),
                    "channel": (
                        str(row["channel"])
                        if row["channel"] is not None
                        else None
                    ),
                    "actor_person_id": (
                        str(row["actor_person_id"])
                        if row["actor_person_id"] is not None
                        else None
                    ),
                    "target_person_id": (
                        str(row["target_person_id"])
                        if row["target_person_id"] is not None
                        else None
                    ),
                    "event_time": str(row["event_time"]),
                    "available_to_engine_at":
                        str(row["available_to_engine_at"]),
                    "ingested_at": str(row["ingested_at"]),
                }
            )

        action_items: list[dict[str, Any]] = []
        for row in actions:
            if str(row["event_id"]) not in eligible_event_ids:
                continue
            action_items.append(
                {
                    "action_id": str(row["action_id"]),
                    "event_id": str(row["event_id"]),
                    "actor_person_id": (
                        str(row["actor_person_id"])
                        if row["actor_person_id"] is not None
                        else None
                    ),
                    "target_person_id": (
                        str(row["target_person_id"])
                        if row["target_person_id"] is not None
                        else None
                    ),
                    "domain": str(row["domain"]),
                    "observed_or_received":
                        str(row["observed_or_received"]),
                    "response_occurred": (
                        bool(row["response_occurred"])
                        if row["response_occurred"]
                        is not None else None
                    ),
                    "response_mode": (
                        str(row["response_mode"])
                        if row["response_mode"] is not None
                        else None
                    ),
                    "comfort_state": (
                        str(row["comfort_state"])
                        if row["comfort_state"] is not None
                        else None
                    ),
                    "reciprocity_level": (
                        int(row["reciprocity_level"])
                        if row["reciprocity_level"]
                        is not None else None
                    ),
                    "initiator": (
                        bool(row["initiator"])
                        if row["initiator"] is not None
                        else None
                    ),
                    "sustain": (
                        bool(row["sustain"])
                        if row["sustain"] is not None
                        else None
                    ),
                    "reinitiation": (
                        bool(row["reinitiation"])
                        if row["reinitiation"] is not None
                        else None
                    ),
                    "escalation": (
                        bool(row["escalation"])
                        if row["escalation"] is not None
                        else None
                    ),
                    "target_class": (
                        str(row["target_class"])
                        if row["target_class"] is not None
                        else None
                    ),
                    "constraint_state": (
                        str(row["constraint_state"])
                        if row["constraint_state"] is not None
                        else None
                    ),
                    "gate_effect": (
                        str(row["gate_effect"])
                        if row["gate_effect"] is not None
                        else None
                    ),
                    "created_at": str(row["created_at"]),
                }
            )

        latest_annotations: dict[str, Any] = {}
        for row in annotation_rows:
            episode_id = str(row["episode_id"])
            if episode_id not in episode_ids:
                continue
            latest_annotations[episode_id] = row
        annotation_items: list[dict[str, Any]] = []
        for episode_id in sorted(latest_annotations):
            row = latest_annotations[episode_id]
            annotation_items.append(
                {
                    "annotation_id": str(
                        row["annotation_id"]
                    ),
                    "episode_id": episode_id,
                    "version": int(row["version"]),
                    "context_regime":
                        str(row["context_regime"]),
                    "domains": _decode(
                        row["domains_json"],
                        [],
                    ),
                    "control_role":
                        str(row["control_role"]),
                    "independence_key":
                        str(row["independence_key"]),
                    "sampling_frame": (
                        str(row["sampling_frame"])
                        if row["sampling_frame"] is not None
                        else None
                    ),
                    "created_at": str(row["created_at"]),
                }
            )

        return {
            "calendar_date": calendar_date,
            "knowledge_cutoff": knowledge_cutoff,
            "events": event_items,
            "actions": action_items,
            "annotations": annotation_items,
        }

    @staticmethod
    def _morphology_event_pattern(
        manifest: dict[str, Any],
    ) -> tuple[list[str], dict[str, Any]]:
        features: set[str] = set()
        channels: Counter[str] = Counter()
        modalities: Counter[str] = Counter()
        domains: Counter[str] = Counter()
        context_regimes: Counter[str] = Counter()
        control_roles: Counter[str] = Counter()
        independence_keys: set[str] = set()
        episode_ids: set[str] = set()

        for event in manifest.get("events") or []:
            episode_ids.add(str(event["episode_id"]))
            modality = str(
                event.get("modality") or ""
            ).strip().lower()
            if modality:
                modalities[modality] += 1
                features.add("modality:" + modality)
            channel = str(
                event.get("channel") or ""
            ).strip().lower()
            if channel:
                channels[channel] += 1
                features.add("channel:" + channel)
            actor = event.get("actor_person_id")
            target = event.get("target_person_id")
            if actor and target:
                direction = (
                    "self:" + str(actor)
                    if str(actor) == str(target)
                    else str(actor) + "->" + str(target)
                )
                features.add(
                    "event_direction:" + direction
                )

        for action in manifest.get("actions") or []:
            action_actor = action.get(
                "actor_person_id"
            )
            action_target = action.get(
                "target_person_id"
            )
            if action_actor and action_target:
                action_direction = (
                    "self:" + str(action_actor)
                    if str(action_actor)
                    == str(action_target)
                    else str(action_actor)
                    + "->"
                    + str(action_target)
                )
                features.add(
                    "action_direction:"
                    + action_direction
                )

            domain = str(
                action.get("domain") or ""
            ).strip().lower()
            if domain:
                domains[domain] += 1
                features.add("domain:" + domain)
            observed = str(
                action.get("observed_or_received") or ""
            ).strip().lower()
            if observed:
                features.add(
                    "observed_or_received:" + observed
                )
            for field in (
                "response_mode",
                "comfort_state",
                "target_class",
                "constraint_state",
                "gate_effect",
            ):
                value = str(
                    action.get(field) or ""
                ).strip().lower()
                if value:
                    features.add(
                        field + ":" + value
                    )
            reciprocity = action.get("reciprocity_level")
            if reciprocity is not None:
                features.add(
                    "reciprocity_level:"
                    + str(int(reciprocity))
                )
            for field in (
                "response_occurred",
                "initiator",
                "sustain",
                "reinitiation",
                "escalation",
            ):
                value = action.get(field)
                if value is not None:
                    features.add(
                        field
                        + ":"
                        + ("true" if bool(value) else "false")
                    )

        for annotation in (
            manifest.get("annotations") or []
        ):
            context = str(
                annotation.get("context_regime") or ""
            ).strip().lower()
            if context:
                context_regimes[context] += 1
                features.add(
                    "context_regime:" + context
                )
            role = str(
                annotation.get("control_role") or ""
            ).strip().lower()
            if role:
                control_roles[role] += 1
                features.add("control_role:" + role)
            independence = str(
                annotation.get("independence_key") or ""
            ).strip()
            if independence:
                independence_keys.add(independence)
            for domain in annotation.get("domains") or []:
                value = str(domain or "").strip().lower()
                if value:
                    domains[value] += 1
                    features.add("domain:" + value)

        for episode_id in episode_ids:
            if episode_id not in {
                str(item.get("episode_id"))
                for item in manifest.get("annotations") or []
            }:
                independence_keys.add(episode_id)

        summary = {
            "event_count":
                len(manifest.get("events") or []),
            "action_count":
                len(manifest.get("actions") or []),
            "episode_count": len(episode_ids),
            "independent_anchor_count":
                len(independence_keys),
            "channel_counts": dict(
                sorted(channels.items())
            ),
            "modality_counts": dict(
                sorted(modalities.items())
            ),
            "domain_counts": dict(
                sorted(domains.items())
            ),
            "context_regime_counts": dict(
                sorted(context_regimes.items())
            ),
            "control_role_counts": dict(
                sorted(control_roles.items())
            ),
            "continuous_action_magnitudes_included":
                False,
        }
        return sorted(features), summary

    @staticmethod
    def _morphology_feature_comparison(
        historical_features: list[str],
        current_features: list[str],
    ) -> dict[str, Any]:
        historical = set(historical_features)
        current = set(current_features)
        shared = sorted(historical & current)
        historical_only = sorted(
            historical - current
        )
        current_only = sorted(current - historical)
        return {
            "status": (
                "STRUCTURAL_MATCH"
                if not historical_only and not current_only
                else "STRUCTURAL_DIFFERENCE"
            ),
            "shared_features": shared,
            "historical_only_features":
                historical_only,
            "current_only_features": current_only,
            "historical_feature_count":
                len(historical),
            "current_feature_count": len(current),
            "shared_feature_count": len(shared),
            "numeric_similarity_score_computed": False,
        }

    @staticmethod
    def _morphology_status(
        state_comparison: dict[str, Any],
        event_comparison: dict[str, Any],
        historical_event_summary: dict[str, Any],
        current_event_summary: dict[str, Any],
    ) -> str:
        if (
            int(historical_event_summary.get(
                "event_count", 0
            )) == 0
            or int(current_event_summary.get(
                "event_count", 0
            )) == 0
        ):
            return "MORPHOLOGY_PARTIAL"
        if (
            state_comparison.get("status")
            == "STRUCTURAL_MATCH"
            and event_comparison.get("status")
            == "STRUCTURAL_MATCH"
        ):
            return "MORPHOLOGY_STRUCTURAL_MATCH"
        return "MORPHOLOGY_STRUCTURAL_DIFFERENCE"

    @staticmethod
    def _morphology_manifest_sha256(
        manifest: dict[str, Any],
    ) -> str:
        payload = dict(manifest)
        payload.pop("knowledge_cutoff", None)
        return hashlib.sha256(
            _json(payload).encode("utf-8")
        ).hexdigest()

    @staticmethod
    def _morphology_fingerprint(
        *,
        relation_id: str,
        alignment: dict[str, Any],
        knowledge_cutoff: str,
        historical_event_pattern_sha256: str,
        current_event_pattern_sha256: str,
        comparison_policy: str,
        historical_state_features: list[str],
        current_state_features: list[str],
        historical_event_features: list[str],
        current_event_features: list[str],
        state_comparison: dict[str, Any],
        event_comparison: dict[str, Any],
        historical_state_summary: dict[str, Any],
        current_state_summary: dict[str, Any],
        historical_event_summary: dict[str, Any],
        current_event_summary: dict[str, Any],
        status: str,
    ) -> str:
        payload = {
            "relation_id": relation_id,
            "alignment_id": alignment["alignment_id"],
            "alignment_fingerprint":
                alignment["alignment_fingerprint"],
            "historical_snapshot_sha256":
                alignment["historical_snapshot_sha256"],
            "current_snapshot_sha256":
                alignment["current_snapshot_sha256"],
            "knowledge_cutoff": knowledge_cutoff,
            "historical_event_pattern_sha256":
                historical_event_pattern_sha256,
            "current_event_pattern_sha256":
                current_event_pattern_sha256,
            "comparison_policy": comparison_policy,
            "historical_state_features":
                historical_state_features,
            "current_state_features":
                current_state_features,
            "historical_event_features":
                historical_event_features,
            "current_event_features":
                current_event_features,
            "state_comparison": state_comparison,
            "event_comparison": event_comparison,
            "historical_state_summary":
                historical_state_summary,
            "current_state_summary":
                current_state_summary,
            "historical_event_summary":
                historical_event_summary,
            "current_event_summary":
                current_event_summary,
            "status": status,
        }
        return hashlib.sha256(
            _json(payload).encode("utf-8")
        ).hexdigest()

    def compare_calendar_morphology(
        self,
        *,
        relation_id: str,
        alignment_id: str,
        note: str = "",
        actor: str = "system",
    ) -> dict[str, Any]:
        relation_id = str(relation_id or "").strip()
        alignment_id = str(alignment_id or "").strip()
        if not relation_id or not alignment_id:
            raise ValueError(
                MORPHOLOGY_COMPARISON_ERROR
                + ": relation_id and alignment_id are required"
            )
        self.store.get_relation(relation_id)
        try:
            alignment = self._calendar_alignment_by_id(
                alignment_id
            )
        except KeyError as exc:
            raise ValueError(
                MORPHOLOGY_COMPARISON_ERROR
                + ": governed calendar alignment not found"
            ) from exc
        if alignment["relation_id"] != relation_id:
            raise ValueError(
                MORPHOLOGY_COMPARISON_ERROR
                + ": alignment belongs to another relation"
            )
        alignment_verification = (
            self.verify_calendar_alignment(alignment_id)
        )
        if not alignment_verification["ok"]:
            raise ValueError(
                MORPHOLOGY_COMPARISON_ERROR
                + ": calendar alignment verification failed"
            )

        historical = self.store.get_snapshot(
            alignment["historical_snapshot_id"]
        )
        current = self.store.get_snapshot(
            alignment["current_snapshot_id"]
        )
        knowledge_cutoff = now()
        historical_manifest = (
            self._morphology_event_manifest(
                relation_id=relation_id,
                calendar_date=alignment[
                    "historical_calendar_date"
                ],
                knowledge_cutoff=knowledge_cutoff,
            )
        )
        current_manifest = self._morphology_event_manifest(
            relation_id=relation_id,
            calendar_date=alignment[
                "current_calendar_date"
            ],
            knowledge_cutoff=knowledge_cutoff,
        )
        historical_event_hash = (
            self._morphology_manifest_sha256(
                historical_manifest
            )
        )
        current_event_hash = (
            self._morphology_manifest_sha256(
                current_manifest
            )
        )
        (
            historical_state_features,
            historical_state_summary,
        ) = self._morphology_state_pattern(historical)
        (
            current_state_features,
            current_state_summary,
        ) = self._morphology_state_pattern(current)
        (
            historical_event_features,
            historical_event_summary,
        ) = self._morphology_event_pattern(
            historical_manifest
        )
        (
            current_event_features,
            current_event_summary,
        ) = self._morphology_event_pattern(
            current_manifest
        )
        state_comparison = (
            self._morphology_feature_comparison(
                historical_state_features,
                current_state_features,
            )
        )
        event_comparison = (
            self._morphology_feature_comparison(
                historical_event_features,
                current_event_features,
            )
        )
        status = self._morphology_status(
            state_comparison,
            event_comparison,
            historical_event_summary,
            current_event_summary,
        )
        comparison_policy = (
            "DESCRIPTIVE_STRUCTURAL_FEATURE_SET_COMPARISON"
        )

        with self.store.connect() as c:
            existing_rows = c.execute(
                """
                SELECT * FROM relational_morphology_comparisons
                WHERE alignment_id=?
                  AND historical_event_pattern_sha256=?
                  AND current_event_pattern_sha256=?
                ORDER BY created_at ASC
                """,
                (
                    alignment_id,
                    historical_event_hash,
                    current_event_hash,
                ),
            ).fetchall()
        for existing in existing_rows:
            item = self._morphology_item(existing)
            if (
                item["historical_state_features"]
                == historical_state_features
                and item["current_state_features"]
                == current_state_features
            ):
                verification = (
                    self.verify_morphology_comparison(
                        item["morphology_id"]
                    )
                )
                if not verification["ok"]:
                    raise RuntimeError(
                        MORPHOLOGY_COMPARISON_ERROR
                        + ": existing morphology readback verification failed"
                    )
                item["verification"] = verification
                item["deduplicated"] = True
                return item

        morphology_id = (
            "rel-morphology-" + uuid.uuid4().hex
        )
        metadata = {
            "source_cluster":
                "C06 Historical Live Comparison",
            "source_capability": "CAP-084",
            "source_input": "event/state patterns",
            "calendar_alignment_required": True,
            "structural_features_only": True,
            "numeric_state_magnitudes_compared": False,
            "continuous_action_magnitudes_compared":
                False,
            "numeric_similarity_score_computed": False,
            "gap_arithmetic_recomputed": False,
            "gap_velocity_recomputed": False,
            "phase_shift_applied": False,
            "outcome_inference_performed": False,
            "formal_selection_inferred": False,
            "consent_inferred": False,
            "hidden_state_inferred": False,
            "observed_morphology_is_formal_choice":
                False,
            "historical_lane_mutated": False,
            "live_lane_mutated": False,
            "source_evidence_mutated": False,
            "creates_evidence": False,
            "knowledge_cutoff_frozen": True,
            "available_to_engine_at_cutoff_enforced":
                True,
            "ingest_cutoff_enforced": True,
            "later_evidence_requires_new_comparison":
                True,
            "negative_control_search_performed": False,
            "negative_control_owner": "transaction 81",
        }
        morphology_fingerprint = (
            self._morphology_fingerprint(
                relation_id=relation_id,
                alignment=alignment,
                knowledge_cutoff=knowledge_cutoff,
                historical_event_pattern_sha256=
                    historical_event_hash,
                current_event_pattern_sha256=
                    current_event_hash,
                comparison_policy=comparison_policy,
                historical_state_features=
                    historical_state_features,
                current_state_features=
                    current_state_features,
                historical_event_features=
                    historical_event_features,
                current_event_features=
                    current_event_features,
                state_comparison=state_comparison,
                event_comparison=event_comparison,
                historical_state_summary=
                    historical_state_summary,
                current_state_summary=
                    current_state_summary,
                historical_event_summary=
                    historical_event_summary,
                current_event_summary=
                    current_event_summary,
                status=status,
            )
        )

        with self.store.connect() as c:
            c.execute(
                """
                INSERT INTO relational_morphology_comparisons(
                    morphology_id,relation_id,alignment_id,
                    alignment_fingerprint,calendar_key,
                    historical_calendar_date,current_calendar_date,
                    historical_snapshot_id,current_snapshot_id,
                    historical_snapshot_sha256,
                    current_snapshot_sha256,knowledge_cutoff,
                    historical_event_pattern_sha256,
                    current_event_pattern_sha256,
                    comparison_policy,
                    historical_state_features_json,
                    current_state_features_json,
                    historical_event_features_json,
                    current_event_features_json,
                    state_comparison_json,event_comparison_json,
                    historical_state_summary_json,
                    current_state_summary_json,
                    historical_event_summary_json,
                    current_event_summary_json,status,
                    morphology_fingerprint,note,metadata_json,
                    created_at
                ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                """,
                (
                    morphology_id,
                    relation_id,
                    alignment_id,
                    alignment["alignment_fingerprint"],
                    alignment["calendar_key"],
                    alignment["historical_calendar_date"],
                    alignment["current_calendar_date"],
                    alignment["historical_snapshot_id"],
                    alignment["current_snapshot_id"],
                    alignment["historical_snapshot_sha256"],
                    alignment["current_snapshot_sha256"],
                    knowledge_cutoff,
                    historical_event_hash,
                    current_event_hash,
                    comparison_policy,
                    _json(historical_state_features),
                    _json(current_state_features),
                    _json(historical_event_features),
                    _json(current_event_features),
                    _json(state_comparison),
                    _json(event_comparison),
                    _json(historical_state_summary),
                    _json(current_state_summary),
                    _json(historical_event_summary),
                    _json(current_event_summary),
                    status,
                    morphology_fingerprint,
                    str(note or "").strip()[:8000],
                    _json(metadata),
                    now(),
                ),
            )
            self.store._audit(
                c,
                relation_id,
                "HISTORIAN_MORPHOLOGY_COMPARED",
                "historian_morphology_comparison",
                morphology_id,
                actor=actor,
                payload={
                    "alignment_id": alignment_id,
                    "calendar_key":
                        alignment["calendar_key"],
                    "knowledge_cutoff": knowledge_cutoff,
                    "status": status,
                    "state_comparison_status":
                        state_comparison["status"],
                    "event_comparison_status":
                        event_comparison["status"],
                    "numeric_similarity_score_computed":
                        False,
                    "formal_selection_inferred": False,
                    "consent_inferred": False,
                },
            )
            row = c.execute(
                """
                SELECT * FROM relational_morphology_comparisons
                WHERE morphology_id=?
                """,
                (morphology_id,),
            ).fetchone()

        item = self._morphology_item(row)
        verification = self.verify_morphology_comparison(
            morphology_id
        )
        if not verification["ok"]:
            raise RuntimeError(
                MORPHOLOGY_COMPARISON_ERROR
                + ": morphology readback verification failed"
            )
        item["verification"] = verification
        item["deduplicated"] = False
        return item

    def list_morphology_comparisons(
        self,
        relation_id: str,
        *,
        alignment_id: str | None = None,
        limit: int = 200,
    ) -> list[dict[str, Any]]:
        self.store.get_relation(relation_id)
        where = ["relation_id=?"]
        args: list[Any] = [str(relation_id).strip()]
        if alignment_id:
            where.append("alignment_id=?")
            args.append(str(alignment_id).strip())
        args.append(max(1, min(1000, int(limit))))
        with self.store.connect() as c:
            rows = c.execute(
                f"""
                SELECT * FROM relational_morphology_comparisons
                WHERE {" AND ".join(where)}
                ORDER BY current_calendar_date DESC,
                         historical_calendar_date DESC,
                         knowledge_cutoff DESC,
                         created_at DESC
                LIMIT ?
                """,
                tuple(args),
            ).fetchall()
        return [
            self._morphology_item(row)
            for row in rows
        ]

    def verify_morphology_comparison(
        self,
        morphology_id: str,
    ) -> dict[str, Any]:
        morphology_id = str(
            morphology_id or ""
        ).strip()
        with self.store.connect() as c:
            row = c.execute(
                """
                SELECT * FROM relational_morphology_comparisons
                WHERE morphology_id=?
                """,
                (morphology_id,),
            ).fetchone()
        if row is None:
            return {
                "ok": False,
                "schema": MORPHOLOGY_COMPARISON_SCHEMA,
                "errors": ["missing_morphology_comparison"],
            }
        item = self._morphology_item(row)
        errors: list[str] = []
        try:
            alignment = self._calendar_alignment_by_id(
                item["alignment_id"]
            )
        except KeyError:
            return {
                "ok": False,
                "schema": MORPHOLOGY_COMPARISON_SCHEMA,
                "morphology_id": morphology_id,
                "errors": ["calendar_alignment_missing"],
            }
        alignment_verification = (
            self.verify_calendar_alignment(
                item["alignment_id"]
            )
        )
        if not alignment_verification["ok"]:
            errors.append("calendar_alignment_invalid")
        if alignment["relation_id"] != item["relation_id"]:
            errors.append("alignment_relation_mismatch")
        for field in (
            "alignment_fingerprint",
            "calendar_key",
            "historical_calendar_date",
            "current_calendar_date",
            "historical_snapshot_id",
            "current_snapshot_id",
            "historical_snapshot_sha256",
            "current_snapshot_sha256",
        ):
            if alignment[field] != item[field]:
                errors.append(field + "_mismatch")

        try:
            historical = self.store.get_snapshot(
                item["historical_snapshot_id"]
            )
            current = self.store.get_snapshot(
                item["current_snapshot_id"]
            )
        except KeyError:
            return {
                "ok": False,
                "schema": MORPHOLOGY_COMPARISON_SCHEMA,
                "morphology_id": morphology_id,
                "errors": errors + ["morphology_snapshot_missing"],
            }
        if (
            self._snapshot_alignment_sha256(historical)
            != item["historical_snapshot_sha256"]
        ):
            errors.append("historical_snapshot_hash_mismatch")
        if (
            self._snapshot_alignment_sha256(current)
            != item["current_snapshot_sha256"]
        ):
            errors.append("current_snapshot_hash_mismatch")

        historical_manifest = (
            self._morphology_event_manifest(
                relation_id=item["relation_id"],
                calendar_date=item[
                    "historical_calendar_date"
                ],
                knowledge_cutoff=item["knowledge_cutoff"],
            )
        )
        current_manifest = self._morphology_event_manifest(
            relation_id=item["relation_id"],
            calendar_date=item["current_calendar_date"],
            knowledge_cutoff=item["knowledge_cutoff"],
        )
        historical_event_hash = (
            self._morphology_manifest_sha256(
                historical_manifest
            )
        )
        current_event_hash = (
            self._morphology_manifest_sha256(
                current_manifest
            )
        )
        if (
            historical_event_hash
            != item["historical_event_pattern_sha256"]
        ):
            errors.append(
                "historical_event_pattern_hash_mismatch"
            )
        if (
            current_event_hash
            != item["current_event_pattern_sha256"]
        ):
            errors.append(
                "current_event_pattern_hash_mismatch"
            )

        (
            historical_state_features,
            historical_state_summary,
        ) = self._morphology_state_pattern(historical)
        (
            current_state_features,
            current_state_summary,
        ) = self._morphology_state_pattern(current)
        (
            historical_event_features,
            historical_event_summary,
        ) = self._morphology_event_pattern(
            historical_manifest
        )
        (
            current_event_features,
            current_event_summary,
        ) = self._morphology_event_pattern(
            current_manifest
        )
        state_comparison = (
            self._morphology_feature_comparison(
                historical_state_features,
                current_state_features,
            )
        )
        event_comparison = (
            self._morphology_feature_comparison(
                historical_event_features,
                current_event_features,
            )
        )
        expected_status = self._morphology_status(
            state_comparison,
            event_comparison,
            historical_event_summary,
            current_event_summary,
        )
        expected_values = (
            (
                "historical_state_features",
                historical_state_features,
            ),
            (
                "current_state_features",
                current_state_features,
            ),
            (
                "historical_event_features",
                historical_event_features,
            ),
            (
                "current_event_features",
                current_event_features,
            ),
            ("state_comparison", state_comparison),
            ("event_comparison", event_comparison),
            (
                "historical_state_summary",
                historical_state_summary,
            ),
            (
                "current_state_summary",
                current_state_summary,
            ),
            (
                "historical_event_summary",
                historical_event_summary,
            ),
            (
                "current_event_summary",
                current_event_summary,
            ),
        )
        for field, expected in expected_values:
            if item[field] != expected:
                errors.append(field + "_mismatch")
        if item["status"] != expected_status:
            errors.append("morphology_status_mismatch")
        if (
            item["comparison_policy"]
            != "DESCRIPTIVE_STRUCTURAL_FEATURE_SET_COMPARISON"
        ):
            errors.append("comparison_policy_mismatch")

        expected_fingerprint = (
            self._morphology_fingerprint(
                relation_id=item["relation_id"],
                alignment=alignment,
                knowledge_cutoff=item[
                    "knowledge_cutoff"
                ],
                historical_event_pattern_sha256=
                    historical_event_hash,
                current_event_pattern_sha256=
                    current_event_hash,
                comparison_policy=(
                    "DESCRIPTIVE_STRUCTURAL_FEATURE_SET_COMPARISON"
                ),
                historical_state_features=
                    historical_state_features,
                current_state_features=
                    current_state_features,
                historical_event_features=
                    historical_event_features,
                current_event_features=
                    current_event_features,
                state_comparison=state_comparison,
                event_comparison=event_comparison,
                historical_state_summary=
                    historical_state_summary,
                current_state_summary=
                    current_state_summary,
                historical_event_summary=
                    historical_event_summary,
                current_event_summary=
                    current_event_summary,
                status=expected_status,
            )
        )
        if (
            item["morphology_fingerprint"]
            != expected_fingerprint
        ):
            errors.append("morphology_fingerprint_mismatch")

        metadata = item.get("metadata") or {}
        if (
            metadata.get("source_capability") != "CAP-084"
            or metadata.get("source_input")
            != "event/state patterns"
            or metadata.get("calendar_alignment_required")
            is not True
            or metadata.get("structural_features_only")
            is not True
            or metadata.get(
                "numeric_state_magnitudes_compared"
            ) is not False
            or metadata.get(
                "continuous_action_magnitudes_compared"
            ) is not False
            or metadata.get(
                "numeric_similarity_score_computed"
            ) is not False
            or metadata.get("gap_arithmetic_recomputed")
            is not False
            or metadata.get("gap_velocity_recomputed")
            is not False
            or metadata.get("phase_shift_applied")
            is not False
            or metadata.get("outcome_inference_performed")
            is not False
            or metadata.get("formal_selection_inferred")
            is not False
            or metadata.get("consent_inferred") is not False
            or metadata.get("hidden_state_inferred")
            is not False
            or metadata.get(
                "observed_morphology_is_formal_choice"
            ) is not False
            or metadata.get("historical_lane_mutated")
            is not False
            or metadata.get("live_lane_mutated")
            is not False
            or metadata.get("source_evidence_mutated")
            is not False
            or metadata.get("creates_evidence") is not False
            or metadata.get("knowledge_cutoff_frozen")
            is not True
            or metadata.get(
                "available_to_engine_at_cutoff_enforced"
            ) is not True
            or metadata.get("ingest_cutoff_enforced")
            is not True
            or metadata.get(
                "later_evidence_requires_new_comparison"
            ) is not True
            or metadata.get(
                "negative_control_search_performed"
            ) is not False
        ):
            errors.append(
                "morphology_authority_boundary_mismatch"
            )

        return {
            "ok": not errors,
            "schema": MORPHOLOGY_COMPARISON_SCHEMA,
            "owner": "Historian/PatternEngine",
            "morphology_id": morphology_id,
            "relation_id": item["relation_id"],
            "alignment_id": item["alignment_id"],
            "knowledge_cutoff": item["knowledge_cutoff"],
            "status": item["status"],
            "errors": errors,
            "authority": {
                "structural_features_only": True,
                "numeric_similarity_score_computed": False,
                "outcome_inference_performed": False,
                "formal_selection_inferred": False,
                "consent_inferred": False,
                "hidden_state_inferred": False,
                "creates_evidence": False,
                "negative_control_search_performed": False,
            },
        }

    @staticmethod
    def _negative_control_item(row: Any) -> dict[str, Any]:
        item = dict(row)
        for key in (
            "results_json",
            "result_episode_ids_json",
            "independent_control_keys_json",
        ):
            item[key[:-5]] = _decode(item.pop(key), [])
        item["metadata"] = _decode(
            item.pop("metadata_json"),
            {},
        )
        item["schema"] = NEGATIVE_CONTROL_SEARCH_SCHEMA
        item["owner"] = "Historian/PatternEngine"
        return item

    def _negative_control_candidates(
        self,
        *,
        relation_id: str,
        knowledge_cutoff: str,
        context_regime: str | None,
        domain: str | None,
        allowed_roles: set[str] | None = None,
    ) -> list[dict[str, Any]]:
        allowed_roles = allowed_roles or {
            "negative_control",
            "neutral_control",
        }
        with self.store.connect() as c:
            events = c.execute(
                """
                SELECT * FROM evidence_events
                WHERE relation_id=?
                ORDER BY event_time,ingest_sequence,event_id
                """,
                (relation_id,),
            ).fetchall()
            actions = c.execute(
                """
                SELECT * FROM action_observations
                WHERE relation_id=?
                ORDER BY created_at,action_id
                """,
                (relation_id,),
            ).fetchall()
            annotation_rows = c.execute(
                """
                SELECT * FROM relational_episode_annotations
                WHERE relation_id=?
                ORDER BY episode_id,version,created_at
                """,
                (relation_id,),
            ).fetchall()

        eligible_events = [
            row
            for row in events
            if self._morphology_at_or_before(
                row["ingested_at"],
                knowledge_cutoff,
            )
            and self._morphology_at_or_before(
                row["available_to_engine_at"],
                knowledge_cutoff,
            )
        ]
        eligible_event_ids = {
            str(row["event_id"])
            for row in eligible_events
        }
        actions_by_event: dict[str, list[Any]] = defaultdict(list)
        for row in actions:
            if (
                str(row["event_id"]) in eligible_event_ids
                and self._morphology_at_or_before(
                    row["created_at"],
                    knowledge_cutoff,
                )
            ):
                actions_by_event[str(row["event_id"])].append(row)

        latest_annotations: dict[str, Any] = {}
        for row in annotation_rows:
            if not self._morphology_at_or_before(
                row["created_at"],
                knowledge_cutoff,
            ):
                continue
            episode_id = str(row["episode_id"])
            prior = latest_annotations.get(episode_id)
            if (
                prior is None
                or int(row["version"]) > int(prior["version"])
            ):
                latest_annotations[episode_id] = row

        episodes: dict[str, dict[str, Any]] = {}
        for row in eligible_events:
            episode_id = str(
                row["episode_id"] or row["event_id"]
            )
            item = episodes.setdefault(
                episode_id,
                {
                    "episode_id": episode_id,
                    "events": [],
                    "source_anchors": set(),
                    "channels": set(),
                    "modalities": set(),
                    "domains": set(),
                    "source_context_regimes": set(),
                },
            )
            item["events"].append(row)
            item["source_anchors"].add(
                (
                    str(row["source_kind"]),
                    str(row["source_ref"]),
                    str(row["source_revision_id"]),
                    str(row["evidence_unit_id"]),
                )
            )
            if row["channel"]:
                item["channels"].add(str(row["channel"]))
            item["modalities"].add(str(row["modality"]))
            event_metadata = _decode(
                row["metadata_json"],
                {},
            )
            if isinstance(event_metadata, dict):
                source_regime = str(
                    event_metadata.get("context_regime") or ""
                ).strip().lower()
                if source_regime:
                    item["source_context_regimes"].add(
                        source_regime
                    )
            for action in actions_by_event.get(
                str(row["event_id"]),
                [],
            ):
                action_domain = str(
                    action["domain"] or ""
                ).strip().lower()
                if action_domain:
                    item["domains"].add(action_domain)

        requested_context = str(
            context_regime or ""
        ).strip().lower()
        requested_domain = str(
            domain or ""
        ).strip().lower()
        results: list[dict[str, Any]] = []
        for episode_id, episode in episodes.items():
            annotation_row = latest_annotations.get(
                episode_id
            )
            annotation = (
                self._annotation(annotation_row)
                if annotation_row is not None
                else None
            )
            control_role = str(
                (annotation or {}).get("control_role")
                or "unknown"
            ).strip().lower()
            if control_role not in allowed_roles:
                continue

            source_regimes = sorted(
                episode["source_context_regimes"]
            )
            effective_context = str(
                (annotation or {}).get("context_regime")
                or (
                    source_regimes[0]
                    if len(source_regimes) == 1
                    else ""
                )
                or "unknown"
            ).strip().lower()
            explicit_domains = {
                str(value or "").strip().lower()
                for value in (
                    (annotation or {}).get("domains")
                    or []
                )
                if str(value or "").strip()
            }
            effective_domains = sorted(
                set(episode["domains"])
                | explicit_domains
            )
            if (
                requested_context
                and effective_context
                != requested_context
            ):
                continue
            if (
                requested_domain
                and requested_domain
                not in effective_domains
            ):
                continue

            events_for_episode = episode["events"]
            results.append(
                {
                    "episode_id": episode_id,
                    "control_role": control_role,
                    "annotation_id": (
                        annotation.get("annotation_id")
                        if annotation else None
                    ),
                    "annotation_version": (
                        int(annotation.get("version"))
                        if annotation else None
                    ),
                    "context_regime": effective_context,
                    "domains": effective_domains,
                    "independence_key": str(
                        (annotation or {}).get(
                            "independence_key"
                        )
                        or episode_id
                    ),
                    "sampling_frame": (
                        (annotation or {}).get(
                            "sampling_frame"
                        )
                    ),
                    "event_count":
                        len(events_for_episode),
                    "source_anchor_count":
                        len(episode["source_anchors"]),
                    "source_anchors": [
                        {
                            "source_kind": anchor[0],
                            "source_ref": anchor[1],
                            "source_revision_id": anchor[2],
                            "evidence_unit_id": anchor[3],
                        }
                        for anchor in sorted(
                            episode["source_anchors"]
                        )
                    ],
                    "channels":
                        sorted(episode["channels"]),
                    "modalities":
                        sorted(episode["modalities"]),
                    "coverage":
                        self._coverage_summary(
                            events_for_episode
                        ),
                    "first_event_time":
                        str(events_for_episode[0]["event_time"]),
                    "last_event_time":
                        str(events_for_episode[-1]["event_time"]),
                }
            )

        results.sort(
            key=lambda item: (
                item["last_event_time"],
                item["episode_id"],
            ),
            reverse=True,
        )
        return results

    @staticmethod
    def _negative_control_source_manifest_sha256(
        *,
        relation_id: str,
        candidate_key: str,
        context_regime: str | None,
        domain: str | None,
        results: list[dict[str, Any]],
    ) -> str:
        payload = {
            "relation_id": relation_id,
            "candidate_key": candidate_key,
            "context_regime": context_regime,
            "domain": domain,
            "results": results,
        }
        return hashlib.sha256(
            _json(payload).encode("utf-8")
        ).hexdigest()

    @staticmethod
    def _negative_control_fingerprint(
        *,
        relation_id: str,
        candidate_key: str,
        knowledge_cutoff: str,
        context_regime: str | None,
        domain: str | None,
        search_policy: str,
        source_manifest_sha256: str,
        results: list[dict[str, Any]],
        status: str,
    ) -> str:
        payload = {
            "relation_id": relation_id,
            "candidate_key": candidate_key,
            "knowledge_cutoff": knowledge_cutoff,
            "context_regime": context_regime,
            "domain": domain,
            "search_policy": search_policy,
            "source_manifest_sha256":
                source_manifest_sha256,
            "results": results,
            "status": status,
        }
        return hashlib.sha256(
            _json(payload).encode("utf-8")
        ).hexdigest()

    def search_negative_controls(
        self,
        *,
        relation_id: str,
        candidate_key: str,
        context_regime: str | None = None,
        domain: str | None = None,
        note: str = "",
        actor: str = "system",
    ) -> dict[str, Any]:
        relation_id = str(relation_id or "").strip()
        candidate_key = str(candidate_key or "").strip()
        if not relation_id or not candidate_key:
            raise ValueError(
                NEGATIVE_CONTROL_SEARCH_ERROR
                + ": relation_id and candidate_key are required"
            )
        self.store.get_relation(relation_id)
        normalized_context = (
            str(context_regime or "").strip().lower()
            or None
        )
        normalized_domain = (
            str(domain or "").strip().lower()
            or None
        )
        knowledge_cutoff = now()
        search_policy = (
            "EXPLICIT_CONTROL_ROLE_WITH_OPTIONAL_EXPLICIT_FILTERS"
        )
        results = self._negative_control_candidates(
            relation_id=relation_id,
            knowledge_cutoff=knowledge_cutoff,
            context_regime=normalized_context,
            domain=normalized_domain,
        )
        result_episode_ids = [
            item["episode_id"]
            for item in results
        ]
        independent_control_keys = sorted(
            {
                str(item["independence_key"])
                for item in results
            }
        )
        status = (
            "NEGATIVE_CONTROLS_FOUND"
            if results
            else "NO_NEGATIVE_CONTROLS_FOUND"
        )
        source_manifest_sha256 = (
            self._negative_control_source_manifest_sha256(
                relation_id=relation_id,
                candidate_key=candidate_key,
                context_regime=normalized_context,
                domain=normalized_domain,
                results=results,
            )
        )

        with self.store.connect() as c:
            existing_rows = c.execute(
                """
                SELECT *
                FROM relational_negative_control_searches
                WHERE relation_id=? AND candidate_key=?
                  AND COALESCE(context_regime,'')=?
                  AND COALESCE(domain,'')=?
                  AND source_manifest_sha256=?
                ORDER BY created_at ASC
                """,
                (
                    relation_id,
                    candidate_key,
                    normalized_context or "",
                    normalized_domain or "",
                    source_manifest_sha256,
                ),
            ).fetchall()
        for row in existing_rows:
            item = self._negative_control_item(row)
            verification = self.verify_negative_control_search(
                item["search_id"]
            )
            if not verification["ok"]:
                raise RuntimeError(
                    NEGATIVE_CONTROL_SEARCH_ERROR
                    + ": existing negative-control search readback verification failed"
                )
            item["verification"] = verification
            item["deduplicated"] = True
            return item

        search_id = (
            "rel-negative-control-" + uuid.uuid4().hex
        )
        search_fingerprint = (
            self._negative_control_fingerprint(
                relation_id=relation_id,
                candidate_key=candidate_key,
                knowledge_cutoff=knowledge_cutoff,
                context_regime=normalized_context,
                domain=normalized_domain,
                search_policy=search_policy,
                source_manifest_sha256=
                    source_manifest_sha256,
                results=results,
                status=status,
            )
        )
        metadata = {
            "source_cluster":
                "C07 calibration archaeology",
            "source_capability": "CAP-085",
            "source_input": "historical episodes",
            "trigger": "calibration candidate",
            "candidate_key_is_trace_label_only": True,
            "control_roles": [
                "negative_control",
                "neutral_control",
            ],
            "explicit_context_filter_only": True,
            "explicit_domain_filter_only": True,
            "automatic_regime_match_performed": False,
            "regime_match_owner": "transaction 82",
            "contradictory_example_retrieval_performed":
                False,
            "contradictory_example_owner":
                "transaction 88",
            "knowledge_cutoff_frozen": True,
            "available_to_engine_at_cutoff_enforced":
                True,
            "ingest_cutoff_enforced": True,
            "annotation_version_cutoff_enforced": True,
            "independence_groups_preserved": True,
            "correlated_episodes_multiply_control_weight":
                False,
            "search_result_is_calibration_approval": False,
            "calibration_promoted": False,
            "outcome_fit_calibration_performed": False,
            "source_evidence_mutated": False,
            "historical_lane_mutated": False,
            "live_lane_mutated": False,
            "creates_evidence": False,
            "hidden_state_inferred": False,
            "consent_inferred": False,
            "formal_selection_inferred": False,
        }
        with self.store.connect() as c:
            c.execute(
                """
                INSERT INTO relational_negative_control_searches(
                    search_id,relation_id,candidate_key,
                    knowledge_cutoff,context_regime,domain,
                    search_policy,source_manifest_sha256,
                    results_json,result_episode_ids_json,
                    independent_control_keys_json,result_count,
                    independent_control_count,status,
                    search_fingerprint,note,metadata_json,
                    created_at
                ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                """,
                (
                    search_id,
                    relation_id,
                    candidate_key,
                    knowledge_cutoff,
                    normalized_context,
                    normalized_domain,
                    search_policy,
                    source_manifest_sha256,
                    _json(results),
                    _json(result_episode_ids),
                    _json(independent_control_keys),
                    len(results),
                    len(independent_control_keys),
                    status,
                    search_fingerprint,
                    str(note or "").strip()[:8000],
                    _json(metadata),
                    now(),
                ),
            )
            self.store._audit(
                c,
                relation_id,
                "HISTORIAN_NEGATIVE_CONTROL_SEARCHED",
                "historian_negative_control_search",
                search_id,
                actor=actor,
                payload={
                    "candidate_key": candidate_key,
                    "context_regime": normalized_context,
                    "domain": normalized_domain,
                    "knowledge_cutoff": knowledge_cutoff,
                    "result_count": len(results),
                    "independent_control_count":
                        len(independent_control_keys),
                    "status": status,
                    "calibration_promoted": False,
                },
            )
            row = c.execute(
                """
                SELECT *
                FROM relational_negative_control_searches
                WHERE search_id=?
                """,
                (search_id,),
            ).fetchone()

        item = self._negative_control_item(row)
        verification = self.verify_negative_control_search(
            search_id
        )
        if not verification["ok"]:
            raise RuntimeError(
                NEGATIVE_CONTROL_SEARCH_ERROR
                + ": negative-control search readback verification failed"
            )
        item["verification"] = verification
        item["deduplicated"] = False
        return item

    def list_negative_control_searches(
        self,
        relation_id: str,
        *,
        candidate_key: str | None = None,
        limit: int = 200,
    ) -> list[dict[str, Any]]:
        self.store.get_relation(relation_id)
        where = ["relation_id=?"]
        args: list[Any] = [str(relation_id).strip()]
        if candidate_key:
            where.append("candidate_key=?")
            args.append(str(candidate_key).strip())
        args.append(max(1, min(1000, int(limit))))
        with self.store.connect() as c:
            rows = c.execute(
                f"""
                SELECT *
                FROM relational_negative_control_searches
                WHERE {" AND ".join(where)}
                ORDER BY created_at DESC
                LIMIT ?
                """,
                tuple(args),
            ).fetchall()
        return [
            self._negative_control_item(row)
            for row in rows
        ]

    def verify_negative_control_search(
        self,
        search_id: str,
    ) -> dict[str, Any]:
        search_id = str(search_id or "").strip()
        with self.store.connect() as c:
            row = c.execute(
                """
                SELECT *
                FROM relational_negative_control_searches
                WHERE search_id=?
                """,
                (search_id,),
            ).fetchone()
        if row is None:
            return {
                "ok": False,
                "schema": NEGATIVE_CONTROL_SEARCH_SCHEMA,
                "errors": ["missing_negative_control_search"],
            }
        item = self._negative_control_item(row)
        errors: list[str] = []

        expected_results = self._negative_control_candidates(
            relation_id=item["relation_id"],
            knowledge_cutoff=item["knowledge_cutoff"],
            context_regime=item["context_regime"],
            domain=item["domain"],
        )
        expected_episode_ids = [
            result["episode_id"]
            for result in expected_results
        ]
        expected_independent_keys = sorted(
            {
                str(result["independence_key"])
                for result in expected_results
            }
        )
        expected_status = (
            "NEGATIVE_CONTROLS_FOUND"
            if expected_results
            else "NO_NEGATIVE_CONTROLS_FOUND"
        )
        expected_source_hash = (
            self._negative_control_source_manifest_sha256(
                relation_id=item["relation_id"],
                candidate_key=item["candidate_key"],
                context_regime=item["context_regime"],
                domain=item["domain"],
                results=expected_results,
            )
        )
        if item["results"] != expected_results:
            errors.append("negative_control_results_mismatch")
        if (
            item["result_episode_ids"]
            != expected_episode_ids
        ):
            errors.append("result_episode_ids_mismatch")
        if (
            item["independent_control_keys"]
            != expected_independent_keys
        ):
            errors.append(
                "independent_control_keys_mismatch"
            )
        if item["result_count"] != len(expected_results):
            errors.append("result_count_mismatch")
        if (
            item["independent_control_count"]
            != len(expected_independent_keys)
        ):
            errors.append(
                "independent_control_count_mismatch"
            )
        if item["status"] != expected_status:
            errors.append("negative_control_status_mismatch")
        if (
            item["source_manifest_sha256"]
            != expected_source_hash
        ):
            errors.append(
                "negative_control_source_manifest_hash_mismatch"
            )
        expected_policy = (
            "EXPLICIT_CONTROL_ROLE_WITH_OPTIONAL_EXPLICIT_FILTERS"
        )
        if item["search_policy"] != expected_policy:
            errors.append("negative_control_policy_mismatch")

        expected_fingerprint = (
            self._negative_control_fingerprint(
                relation_id=item["relation_id"],
                candidate_key=item["candidate_key"],
                knowledge_cutoff=item["knowledge_cutoff"],
                context_regime=item["context_regime"],
                domain=item["domain"],
                search_policy=expected_policy,
                source_manifest_sha256=
                    expected_source_hash,
                results=expected_results,
                status=expected_status,
            )
        )
        if (
            item["search_fingerprint"]
            != expected_fingerprint
        ):
            errors.append(
                "negative_control_fingerprint_mismatch"
            )

        metadata = item.get("metadata") or {}
        if (
            metadata.get("source_capability") != "CAP-085"
            or metadata.get("source_input")
            != "historical episodes"
            or metadata.get("trigger")
            != "calibration candidate"
            or metadata.get(
                "candidate_key_is_trace_label_only"
            ) is not True
            or metadata.get("control_roles")
            != ["negative_control", "neutral_control"]
            or metadata.get(
                "explicit_context_filter_only"
            ) is not True
            or metadata.get(
                "explicit_domain_filter_only"
            ) is not True
            or metadata.get(
                "automatic_regime_match_performed"
            ) is not False
            or metadata.get(
                "contradictory_example_retrieval_performed"
            ) is not False
            or metadata.get("knowledge_cutoff_frozen")
            is not True
            or metadata.get(
                "available_to_engine_at_cutoff_enforced"
            ) is not True
            or metadata.get("ingest_cutoff_enforced")
            is not True
            or metadata.get(
                "annotation_version_cutoff_enforced"
            ) is not True
            or metadata.get(
                "independence_groups_preserved"
            ) is not True
            or metadata.get(
                "correlated_episodes_multiply_control_weight"
            ) is not False
            or metadata.get(
                "search_result_is_calibration_approval"
            ) is not False
            or metadata.get("calibration_promoted")
            is not False
            or metadata.get(
                "outcome_fit_calibration_performed"
            ) is not False
            or metadata.get("source_evidence_mutated")
            is not False
            or metadata.get("historical_lane_mutated")
            is not False
            or metadata.get("live_lane_mutated")
            is not False
            or metadata.get("creates_evidence") is not False
            or metadata.get("hidden_state_inferred")
            is not False
            or metadata.get("consent_inferred") is not False
            or metadata.get("formal_selection_inferred")
            is not False
        ):
            errors.append(
                "negative_control_authority_boundary_mismatch"
            )

        return {
            "ok": not errors,
            "schema": NEGATIVE_CONTROL_SEARCH_SCHEMA,
            "owner": "Historian/PatternEngine",
            "search_id": search_id,
            "relation_id": item["relation_id"],
            "candidate_key": item["candidate_key"],
            "knowledge_cutoff": item["knowledge_cutoff"],
            "status": item["status"],
            "errors": errors,
            "authority": {
                "control_roles_only": True,
                "automatic_regime_match_performed": False,
                "contradictory_example_retrieval_performed":
                    False,
                "calibration_promoted": False,
                "creates_evidence": False,
                "hidden_state_inferred": False,
                "consent_inferred": False,
                "formal_selection_inferred": False,
            },
        }

    @staticmethod
    def _contradictory_example_item(row: Any) -> dict[str, Any]:
        item = dict(row)
        for key in (
            "results_json",
            "result_episode_ids_json",
            "independent_contradiction_keys_json",
        ):
            item[key[:-5]] = _decode(item.pop(key), [])
        item["metadata"] = _decode(
            item.pop("metadata_json"),
            {},
        )
        item["schema"] = CONTRADICTORY_EXAMPLE_SEARCH_SCHEMA
        item["owner"] = "Historian/PatternEngine"
        return item

    def _contradictory_example_candidates(
        self,
        *,
        relation_id: str,
        knowledge_cutoff: str,
        context_regime: str | None,
        domain: str | None,
    ) -> list[dict[str, Any]]:
        return self._negative_control_candidates(
            relation_id=relation_id,
            knowledge_cutoff=knowledge_cutoff,
            context_regime=context_regime,
            domain=domain,
            allowed_roles={"contradictory"},
        )

    @staticmethod
    def _contradictory_example_source_manifest_sha256(
        *,
        relation_id: str,
        claim_key: str,
        context_regime: str | None,
        domain: str | None,
        results: list[dict[str, Any]],
    ) -> str:
        payload = {
            "relation_id": relation_id,
            "claim_key": claim_key,
            "context_regime": context_regime,
            "domain": domain,
            "results": results,
        }
        return hashlib.sha256(
            _json(payload).encode("utf-8")
        ).hexdigest()

    @staticmethod
    def _contradictory_example_fingerprint(
        *,
        relation_id: str,
        claim_key: str,
        knowledge_cutoff: str,
        context_regime: str | None,
        domain: str | None,
        search_policy: str,
        source_manifest_sha256: str,
        results: list[dict[str, Any]],
        status: str,
    ) -> str:
        payload = {
            "relation_id": relation_id,
            "claim_key": claim_key,
            "knowledge_cutoff": knowledge_cutoff,
            "context_regime": context_regime,
            "domain": domain,
            "search_policy": search_policy,
            "source_manifest_sha256": source_manifest_sha256,
            "results": results,
            "status": status,
        }
        return hashlib.sha256(
            _json(payload).encode("utf-8")
        ).hexdigest()

    def search_contradictory_examples(
        self,
        *,
        relation_id: str,
        claim_key: str,
        context_regime: str | None = None,
        domain: str | None = None,
        note: str = "",
        actor: str = "system",
    ) -> dict[str, Any]:
        relation_id = str(relation_id or "").strip()
        claim_key = str(claim_key or "").strip()
        if not relation_id or not claim_key:
            raise ValueError(
                CONTRADICTORY_EXAMPLE_SEARCH_ERROR
                + ": relation_id and claim_key are required"
            )
        self.store.get_relation(relation_id)
        normalized_context = (
            str(context_regime or "").strip().lower()
            or None
        )
        normalized_domain = (
            str(domain or "").strip().lower()
            or None
        )
        knowledge_cutoff = now()
        search_policy = (
            "EXPLICIT_CONTRADICTORY_ROLE_WITH_OPTIONAL_EXPLICIT_FILTERS"
        )
        results = self._contradictory_example_candidates(
            relation_id=relation_id,
            knowledge_cutoff=knowledge_cutoff,
            context_regime=normalized_context,
            domain=normalized_domain,
        )
        result_episode_ids = [
            item["episode_id"]
            for item in results
        ]
        independent_contradiction_keys = sorted(
            {
                str(item["independence_key"])
                for item in results
            }
        )
        status = (
            "CONTRADICTORY_EXAMPLES_FOUND"
            if results
            else "NO_CONTRADICTORY_EXAMPLES_FOUND"
        )
        source_manifest_sha256 = (
            self._contradictory_example_source_manifest_sha256(
                relation_id=relation_id,
                claim_key=claim_key,
                context_regime=normalized_context,
                domain=normalized_domain,
                results=results,
            )
        )

        with self.store.connect() as c:
            existing_rows = c.execute(
                """
                SELECT *
                FROM relational_contradictory_example_searches
                WHERE relation_id=? AND claim_key=?
                  AND COALESCE(context_regime,'')=?
                  AND COALESCE(domain,'')=?
                  AND source_manifest_sha256=?
                ORDER BY created_at ASC
                """,
                (
                    relation_id,
                    claim_key,
                    normalized_context or "",
                    normalized_domain or "",
                    source_manifest_sha256,
                ),
            ).fetchall()
        for row in existing_rows:
            item = self._contradictory_example_item(row)
            verification = self.verify_contradictory_example_search(
                item["search_id"]
            )
            if not verification["ok"]:
                raise RuntimeError(
                    CONTRADICTORY_EXAMPLE_SEARCH_ERROR
                    + ": existing contradictory-example search "
                    "readback verification failed"
                )
            item["verification"] = verification
            item["deduplicated"] = True
            return item

        search_id = (
            "rel-contradictory-example-" + uuid.uuid4().hex
        )
        search_fingerprint = (
            self._contradictory_example_fingerprint(
                relation_id=relation_id,
                claim_key=claim_key,
                knowledge_cutoff=knowledge_cutoff,
                context_regime=normalized_context,
                domain=normalized_domain,
                search_policy=search_policy,
                source_manifest_sha256=source_manifest_sha256,
                results=results,
                status=status,
            )
        )
        metadata = {
            "source_cluster": "RC7 Historian",
            "source_capability": "CAP-092",
            "source_contract_class": "EXPLICIT",
            "source_input": "historical index",
            "trigger": "strong pattern claim",
            "claim_key_is_trace_label_only": True,
            "contradictory_roles": ["contradictory"],
            "explicit_context_filter_only": True,
            "explicit_domain_filter_only": True,
            "automatic_regime_match_performed": False,
            "regime_match_owner": "transaction 82",
            "negative_control_search_performed": False,
            "negative_control_owner": "transaction 81",
            "knowledge_cutoff_frozen": True,
            "available_to_engine_at_cutoff_enforced": True,
            "ingest_cutoff_enforced": True,
            "annotation_version_cutoff_enforced": True,
            "independence_groups_preserved": True,
            "correlated_episodes_multiply_contradiction_weight": False,
            "search_result_is_claim_approval": False,
            "search_result_is_claim_rejection": False,
            "claim_validated": False,
            "claim_falsified": False,
            "outcome_fit_inference_performed": False,
            "source_evidence_mutated": False,
            "historical_lane_mutated": False,
            "live_lane_mutated": False,
            "creates_evidence": False,
            "hidden_state_inferred": False,
            "consent_inferred": False,
            "formal_selection_inferred": False,
        }
        with self.store.connect() as c:
            c.execute(
                """
                INSERT INTO relational_contradictory_example_searches(
                    search_id,relation_id,claim_key,
                    knowledge_cutoff,context_regime,domain,
                    search_policy,source_manifest_sha256,
                    results_json,result_episode_ids_json,
                    independent_contradiction_keys_json,result_count,
                    independent_contradiction_count,status,
                    search_fingerprint,note,metadata_json,
                    created_at
                ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                """,
                (
                    search_id,
                    relation_id,
                    claim_key,
                    knowledge_cutoff,
                    normalized_context,
                    normalized_domain,
                    search_policy,
                    source_manifest_sha256,
                    _json(results),
                    _json(result_episode_ids),
                    _json(independent_contradiction_keys),
                    len(results),
                    len(independent_contradiction_keys),
                    status,
                    search_fingerprint,
                    str(note or "").strip()[:8000],
                    _json(metadata),
                    now(),
                ),
            )
            self.store._audit(
                c,
                relation_id,
                "HISTORIAN_CONTRADICTORY_EXAMPLES_SEARCHED",
                "historian_contradictory_example_search",
                search_id,
                actor=actor,
                payload={
                    "claim_key": claim_key,
                    "context_regime": normalized_context,
                    "domain": normalized_domain,
                    "knowledge_cutoff": knowledge_cutoff,
                    "result_count": len(results),
                    "independent_contradiction_count":
                        len(independent_contradiction_keys),
                    "status": status,
                    "claim_validated": False,
                    "claim_falsified": False,
                },
            )
            row = c.execute(
                """
                SELECT *
                FROM relational_contradictory_example_searches
                WHERE search_id=?
                """,
                (search_id,),
            ).fetchone()

        item = self._contradictory_example_item(row)
        verification = self.verify_contradictory_example_search(
            search_id
        )
        if not verification["ok"]:
            raise RuntimeError(
                CONTRADICTORY_EXAMPLE_SEARCH_ERROR
                + ": contradictory-example search readback "
                "verification failed"
            )
        item["verification"] = verification
        item["deduplicated"] = False
        return item

    def list_contradictory_example_searches(
        self,
        relation_id: str,
        *,
        claim_key: str | None = None,
        limit: int = 200,
    ) -> list[dict[str, Any]]:
        self.store.get_relation(relation_id)
        where = ["relation_id=?"]
        args: list[Any] = [str(relation_id).strip()]
        if claim_key:
            where.append("claim_key=?")
            args.append(str(claim_key).strip())
        args.append(max(1, min(1000, int(limit))))
        with self.store.connect() as c:
            rows = c.execute(
                f"""
                SELECT *
                FROM relational_contradictory_example_searches
                WHERE {" AND ".join(where)}
                ORDER BY created_at DESC
                LIMIT ?
                """,
                tuple(args),
            ).fetchall()
        return [
            self._contradictory_example_item(row)
            for row in rows
        ]

    def verify_contradictory_example_search(
        self,
        search_id: str,
    ) -> dict[str, Any]:
        search_id = str(search_id or "").strip()
        with self.store.connect() as c:
            row = c.execute(
                """
                SELECT *
                FROM relational_contradictory_example_searches
                WHERE search_id=?
                """,
                (search_id,),
            ).fetchone()
        if row is None:
            return {
                "ok": False,
                "schema": CONTRADICTORY_EXAMPLE_SEARCH_SCHEMA,
                "errors": ["missing_contradictory_example_search"],
            }
        item = self._contradictory_example_item(row)
        errors: list[str] = []

        expected_results = self._contradictory_example_candidates(
            relation_id=item["relation_id"],
            knowledge_cutoff=item["knowledge_cutoff"],
            context_regime=item["context_regime"],
            domain=item["domain"],
        )
        expected_episode_ids = [
            result["episode_id"]
            for result in expected_results
        ]
        expected_independent_keys = sorted(
            {
                str(result["independence_key"])
                for result in expected_results
            }
        )
        expected_status = (
            "CONTRADICTORY_EXAMPLES_FOUND"
            if expected_results
            else "NO_CONTRADICTORY_EXAMPLES_FOUND"
        )
        expected_source_hash = (
            self._contradictory_example_source_manifest_sha256(
                relation_id=item["relation_id"],
                claim_key=item["claim_key"],
                context_regime=item["context_regime"],
                domain=item["domain"],
                results=expected_results,
            )
        )
        if item["results"] != expected_results:
            errors.append("contradictory_example_results_mismatch")
        if item["result_episode_ids"] != expected_episode_ids:
            errors.append("result_episode_ids_mismatch")
        if (
            item["independent_contradiction_keys"]
            != expected_independent_keys
        ):
            errors.append(
                "independent_contradiction_keys_mismatch"
            )
        if item["result_count"] != len(expected_results):
            errors.append("result_count_mismatch")
        if (
            item["independent_contradiction_count"]
            != len(expected_independent_keys)
        ):
            errors.append(
                "independent_contradiction_count_mismatch"
            )
        if item["status"] != expected_status:
            errors.append(
                "contradictory_example_status_mismatch"
            )
        if (
            item["source_manifest_sha256"]
            != expected_source_hash
        ):
            errors.append(
                "contradictory_example_source_manifest_hash_mismatch"
            )
        expected_policy = (
            "EXPLICIT_CONTRADICTORY_ROLE_WITH_OPTIONAL_EXPLICIT_FILTERS"
        )
        if item["search_policy"] != expected_policy:
            errors.append(
                "contradictory_example_policy_mismatch"
            )

        expected_fingerprint = (
            self._contradictory_example_fingerprint(
                relation_id=item["relation_id"],
                claim_key=item["claim_key"],
                knowledge_cutoff=item["knowledge_cutoff"],
                context_regime=item["context_regime"],
                domain=item["domain"],
                search_policy=expected_policy,
                source_manifest_sha256=expected_source_hash,
                results=expected_results,
                status=expected_status,
            )
        )
        if item["search_fingerprint"] != expected_fingerprint:
            errors.append(
                "contradictory_example_fingerprint_mismatch"
            )

        metadata = item.get("metadata") or {}
        required_false = (
            "automatic_regime_match_performed",
            "negative_control_search_performed",
            "correlated_episodes_multiply_contradiction_weight",
            "search_result_is_claim_approval",
            "search_result_is_claim_rejection",
            "claim_validated",
            "claim_falsified",
            "outcome_fit_inference_performed",
            "source_evidence_mutated",
            "historical_lane_mutated",
            "live_lane_mutated",
            "creates_evidence",
            "hidden_state_inferred",
            "consent_inferred",
            "formal_selection_inferred",
        )
        required_true = (
            "claim_key_is_trace_label_only",
            "explicit_context_filter_only",
            "explicit_domain_filter_only",
            "knowledge_cutoff_frozen",
            "available_to_engine_at_cutoff_enforced",
            "ingest_cutoff_enforced",
            "annotation_version_cutoff_enforced",
            "independence_groups_preserved",
        )
        if (
            metadata.get("source_capability") != "CAP-092"
            or metadata.get("source_input") != "historical index"
            or metadata.get("trigger") != "strong pattern claim"
            or metadata.get("contradictory_roles")
            != ["contradictory"]
            or any(
                metadata.get(key) is not False
                for key in required_false
            )
            or any(
                metadata.get(key) is not True
                for key in required_true
            )
        ):
            errors.append(
                "contradictory_example_authority_boundary_mismatch"
            )

        return {
            "ok": not errors,
            "schema": CONTRADICTORY_EXAMPLE_SEARCH_SCHEMA,
            "owner": "Historian/PatternEngine",
            "search_id": search_id,
            "relation_id": item["relation_id"],
            "claim_key": item["claim_key"],
            "knowledge_cutoff": item["knowledge_cutoff"],
            "status": item["status"],
            "errors": errors,
            "authority": {
                "explicit_contradictory_roles_only": True,
                "automatic_regime_match_performed": False,
                "negative_control_search_performed": False,
                "claim_validated": False,
                "claim_falsified": False,
                "creates_evidence": False,
                "hidden_state_inferred": False,
                "consent_inferred": False,
                "formal_selection_inferred": False,
            },
        }

    @staticmethod
    def _regime_timestamp(value: Any) -> datetime.datetime:
        text = str(value or "").strip()
        if text.endswith(("Z", "z")):
            text = text[:-1] + "+00:00"
        try:
            parsed = datetime.datetime.fromisoformat(text)
        except (TypeError, ValueError) as exc:
            raise ValueError(
                REGIME_ANALOGUE_SEARCH_ERROR
                + ": invalid regime-match timestamp"
            ) from exc
        if parsed.tzinfo is None or parsed.utcoffset() is None:
            raise ValueError(
                REGIME_ANALOGUE_SEARCH_ERROR
                + ": regime-match timestamps must be timezone-aware"
            )
        return parsed.astimezone(datetime.timezone.utc)

    @classmethod
    def _regime_at_or_before(
        cls,
        value: Any,
        cutoff: str,
    ) -> bool:
        return (
            cls._regime_timestamp(value)
            <= cls._regime_timestamp(cutoff)
        )

    @staticmethod
    def _regime_analogue_item(row: Any) -> dict[str, Any]:
        item = dict(row)
        item["current_signature"] = _decode(
            item.pop("current_signature_json"),
            {},
        )
        item["results"] = _decode(
            item.pop("results_json"),
            [],
        )
        item["result_episode_ids"] = _decode(
            item.pop("result_episode_ids_json"),
            [],
        )
        item["independent_analogue_keys"] = _decode(
            item.pop("independent_analogue_keys_json"),
            [],
        )
        item["metadata"] = _decode(
            item.pop("metadata_json"),
            {},
        )
        item["schema"] = REGIME_ANALOGUE_SEARCH_SCHEMA
        item["owner"] = "Historian/PatternEngine"
        return item

    def _regime_episode_catalog(
        self,
        *,
        relation_id: str,
        knowledge_cutoff: str,
    ) -> dict[str, dict[str, Any]]:
        with self.store.connect() as c:
            events = c.execute(
                """
                SELECT * FROM evidence_events
                WHERE relation_id=?
                ORDER BY event_time,ingest_sequence,event_id
                """,
                (relation_id,),
            ).fetchall()
            actions = c.execute(
                """
                SELECT * FROM action_observations
                WHERE relation_id=?
                ORDER BY created_at,action_id
                """,
                (relation_id,),
            ).fetchall()
            annotation_rows = c.execute(
                """
                SELECT * FROM relational_episode_annotations
                WHERE relation_id=?
                ORDER BY episode_id,version,created_at
                """,
                (relation_id,),
            ).fetchall()

        eligible_events = [
            row
            for row in events
            if self._regime_at_or_before(
                row["ingested_at"],
                knowledge_cutoff,
            )
            and self._regime_at_or_before(
                row["available_to_engine_at"],
                knowledge_cutoff,
            )
        ]
        eligible_event_ids = {
            str(row["event_id"])
            for row in eligible_events
        }
        actions_by_event: dict[str, list[Any]] = defaultdict(list)
        for row in actions:
            if (
                str(row["event_id"]) in eligible_event_ids
                and self._regime_at_or_before(
                    row["created_at"],
                    knowledge_cutoff,
                )
            ):
                actions_by_event[str(row["event_id"])].append(row)

        latest_annotations: dict[str, Any] = {}
        for row in annotation_rows:
            if not self._regime_at_or_before(
                row["created_at"],
                knowledge_cutoff,
            ):
                continue
            episode_id = str(row["episode_id"])
            prior = latest_annotations.get(episode_id)
            if (
                prior is None
                or int(row["version"]) > int(prior["version"])
            ):
                latest_annotations[episode_id] = row

        episodes: dict[str, dict[str, Any]] = {}
        for row in eligible_events:
            episode_id = str(
                row["episode_id"] or row["event_id"]
            )
            episode = episodes.setdefault(
                episode_id,
                {
                    "episode_id": episode_id,
                    "events": [],
                    "source_anchors": set(),
                    "channels": set(),
                    "modalities": set(),
                    "domains": set(),
                    "source_context_regimes": set(),
                },
            )
            episode["events"].append(row)
            episode["source_anchors"].add(
                (
                    str(row["source_kind"]),
                    str(row["source_ref"]),
                    str(row["source_revision_id"]),
                    str(row["evidence_unit_id"]),
                )
            )
            if row["channel"]:
                episode["channels"].add(str(row["channel"]))
            episode["modalities"].add(str(row["modality"]))
            event_metadata = _decode(
                row["metadata_json"],
                {},
            )
            if isinstance(event_metadata, dict):
                source_regime = str(
                    event_metadata.get("context_regime") or ""
                ).strip().lower()
                if source_regime:
                    episode["source_context_regimes"].add(
                        source_regime
                    )
            for action in actions_by_event.get(
                str(row["event_id"]),
                [],
            ):
                domain = str(
                    action["domain"] or ""
                ).strip().lower()
                if domain:
                    episode["domains"].add(domain)

        catalog: dict[str, dict[str, Any]] = {}
        for episode_id, episode in episodes.items():
            annotation_row = latest_annotations.get(episode_id)
            annotation = (
                self._annotation(annotation_row)
                if annotation_row is not None
                else None
            )
            source_regimes = sorted(
                episode["source_context_regimes"]
            )
            context_regime = str(
                (annotation or {}).get("context_regime")
                or (
                    source_regimes[0]
                    if len(source_regimes) == 1
                    else ""
                )
                or "unknown"
            ).strip().lower()
            explicit_domains = {
                str(value or "").strip().lower()
                for value in (
                    (annotation or {}).get("domains")
                    or []
                )
                if str(value or "").strip()
            }
            domains = sorted(
                set(episode["domains"])
                | explicit_domains
            )
            events_for_episode = episode["events"]
            catalog[episode_id] = {
                "episode_id": episode_id,
                "context_regime": context_regime,
                "domains": domains,
                "channels": sorted(episode["channels"]),
                "modalities": sorted(episode["modalities"]),
                "source_context_regimes": source_regimes,
                "annotation_id": (
                    annotation.get("annotation_id")
                    if annotation else None
                ),
                "annotation_version": (
                    int(annotation.get("version"))
                    if annotation else None
                ),
                "control_role": str(
                    (annotation or {}).get("control_role")
                    or "unknown"
                ).strip().lower(),
                "independence_key": str(
                    (annotation or {}).get(
                        "independence_key"
                    )
                    or episode_id
                ),
                "sampling_frame": (
                    (annotation or {}).get("sampling_frame")
                ),
                "event_count": len(events_for_episode),
                "source_anchor_count": len(
                    episode["source_anchors"]
                ),
                "source_anchors": [
                    {
                        "source_kind": anchor[0],
                        "source_ref": anchor[1],
                        "source_revision_id": anchor[2],
                        "evidence_unit_id": anchor[3],
                    }
                    for anchor in sorted(
                        episode["source_anchors"]
                    )
                ],
                "coverage": self._coverage_summary(
                    events_for_episode
                ),
                "first_event_time": str(
                    events_for_episode[0]["event_time"]
                ),
                "last_event_time": str(
                    events_for_episode[-1]["event_time"]
                ),
            }
        return catalog

    def _regime_analogue_candidates(
        self,
        *,
        relation_id: str,
        current_episode_id: str,
        knowledge_cutoff: str,
    ) -> tuple[dict[str, Any], list[dict[str, Any]]]:
        catalog = self._regime_episode_catalog(
            relation_id=relation_id,
            knowledge_cutoff=knowledge_cutoff,
        )
        current = catalog.get(current_episode_id)
        if current is None:
            raise KeyError(current_episode_id)
        current_context = str(
            current["context_regime"] or "unknown"
        ).strip().lower()
        if current_context == "unknown":
            raise ValueError(
                REGIME_ANALOGUE_SEARCH_ERROR
                + ": current packet context_regime is unknown"
            )

        current_domains = list(current["domains"])
        current_first = self._regime_timestamp(
            current["first_event_time"]
        )
        current_signature = dict(current)
        current_signature.update(
            {
                "message_text_consulted": False,
                "summary_wording_consulted": False,
                "outcome_fields_consulted": False,
                "control_role_used_for_selection": False,
            }
        )

        results: list[dict[str, Any]] = []
        for episode_id, episode in catalog.items():
            if episode_id == current_episode_id:
                continue
            if (
                self._regime_timestamp(
                    episode["last_event_time"]
                )
                >= current_first
            ):
                continue
            if (
                str(episode["context_regime"])
                .strip().lower()
                != current_context
            ):
                continue

            candidate_domains = list(episode["domains"])
            shared_domains = sorted(
                set(current_domains)
                & set(candidate_domains)
            )
            if current_domains:
                if not shared_domains:
                    continue
                if set(candidate_domains) == set(current_domains):
                    match_class = "EXACT_RELEVANT_REGIME"
                    domain_basis = "EXACT_DOMAIN_SET"
                else:
                    match_class = "COMPATIBLE_RELEVANT_REGIME"
                    domain_basis = "EXPLICIT_DOMAIN_OVERLAP"
            else:
                match_class = "CONTEXT_ONLY_RELEVANT_REGIME"
                domain_basis = "CURRENT_DOMAIN_UNSPECIFIED"

            result = dict(episode)
            result.update(
                {
                    "match_class": match_class,
                    "matched_dimensions": (
                        ["context_regime", "domains"]
                        if current_domains
                        else ["context_regime"]
                    ),
                    "domain_basis": domain_basis,
                    "current_domains": current_domains,
                    "shared_domains": shared_domains,
                    "message_text_consulted": False,
                    "summary_wording_consulted": False,
                    "outcome_fields_consulted": False,
                    "control_role_used_for_selection": False,
                    "contradictory_role_used_for_ranking": False,
                }
            )
            results.append(result)

        class_rank = {
            "EXACT_RELEVANT_REGIME": 0,
            "COMPATIBLE_RELEVANT_REGIME": 1,
            "CONTEXT_ONLY_RELEVANT_REGIME": 2,
        }
        results.sort(
            key=lambda item: (
                class_rank[item["match_class"]],
                -self._regime_timestamp(
                    item["last_event_time"]
                ).timestamp(),
                item["episode_id"],
            )
        )
        return current_signature, results

    @staticmethod
    def _regime_analogue_source_manifest_sha256(
        *,
        relation_id: str,
        current_signature: dict[str, Any],
        results: list[dict[str, Any]],
    ) -> str:
        payload = {
            "relation_id": relation_id,
            "current_signature": current_signature,
            "results": results,
        }
        return hashlib.sha256(
            _json(payload).encode("utf-8")
        ).hexdigest()

    @staticmethod
    def _regime_analogue_fingerprint(
        *,
        relation_id: str,
        current_episode_id: str,
        knowledge_cutoff: str,
        match_policy: str,
        current_signature: dict[str, Any],
        source_manifest_sha256: str,
        results: list[dict[str, Any]],
        status: str,
    ) -> str:
        payload = {
            "relation_id": relation_id,
            "current_episode_id": current_episode_id,
            "knowledge_cutoff": knowledge_cutoff,
            "match_policy": match_policy,
            "current_signature": current_signature,
            "source_manifest_sha256":
                source_manifest_sha256,
            "results": results,
            "status": status,
        }
        return hashlib.sha256(
            _json(payload).encode("utf-8")
        ).hexdigest()

    def retrieve_regime_analogues(
        self,
        *,
        relation_id: str,
        current_episode_id: str,
        note: str = "",
        actor: str = "system",
    ) -> dict[str, Any]:
        relation_id = str(relation_id or "").strip()
        current_episode_id = str(
            current_episode_id or ""
        ).strip()
        if not relation_id or not current_episode_id:
            raise ValueError(
                REGIME_ANALOGUE_SEARCH_ERROR
                + ": relation_id and current_episode_id are required"
            )
        self.store.get_relation(relation_id)
        knowledge_cutoff = now()
        match_policy = (
            "EXACT_CONTEXT_PLUS_EXPLICIT_DOMAIN_OVERLAP_"
            "WITHOUT_WORDING_OR_OUTCOME"
        )
        current_signature, results = (
            self._regime_analogue_candidates(
                relation_id=relation_id,
                current_episode_id=current_episode_id,
                knowledge_cutoff=knowledge_cutoff,
            )
        )
        result_episode_ids = [
            item["episode_id"]
            for item in results
        ]
        independent_analogue_keys = sorted(
            {
                str(item["independence_key"])
                for item in results
            }
        )
        exact_match_count = sum(
            item["match_class"]
            == "EXACT_RELEVANT_REGIME"
            for item in results
        )
        compatible_match_count = sum(
            item["match_class"]
            == "COMPATIBLE_RELEVANT_REGIME"
            for item in results
        )
        context_only_match_count = sum(
            item["match_class"]
            == "CONTEXT_ONLY_RELEVANT_REGIME"
            for item in results
        )
        status = (
            "REGIME_ANALOGUES_FOUND"
            if results
            else "NO_REGIME_ANALOGUES_FOUND"
        )
        source_manifest_sha256 = (
            self._regime_analogue_source_manifest_sha256(
                relation_id=relation_id,
                current_signature=current_signature,
                results=results,
            )
        )

        with self.store.connect() as c:
            existing_rows = c.execute(
                """
                SELECT *
                FROM relational_regime_analogue_searches
                WHERE relation_id=?
                  AND current_episode_id=?
                  AND source_manifest_sha256=?
                ORDER BY created_at ASC
                """,
                (
                    relation_id,
                    current_episode_id,
                    source_manifest_sha256,
                ),
            ).fetchall()
        for row in existing_rows:
            item = self._regime_analogue_item(row)
            verification = self.verify_regime_analogue_search(
                item["search_id"]
            )
            if not verification["ok"]:
                raise RuntimeError(
                    REGIME_ANALOGUE_SEARCH_ERROR
                    + ": existing regime analogue readback verification failed"
                )
            item["verification"] = verification
            item["deduplicated"] = True
            return item

        search_id = (
            "rel-regime-analogue-" + uuid.uuid4().hex
        )
        search_fingerprint = (
            self._regime_analogue_fingerprint(
                relation_id=relation_id,
                current_episode_id=current_episode_id,
                knowledge_cutoff=knowledge_cutoff,
                match_policy=match_policy,
                current_signature=current_signature,
                source_manifest_sha256=
                    source_manifest_sha256,
                results=results,
                status=status,
            )
        )
        metadata = {
            "source_cluster": "RC7",
            "source_capability": "CAP-086",
            "source_input": "current regime + history",
            "trigger": "current packet",
            "pattern_fixture": "PAT-075",
            "relevant_regime_match_performed": True,
            "exact_context_required": True,
            "explicit_domain_overlap_required_when_current_has_domains":
                True,
            "current_domain_unspecified_is_context_only": True,
            "message_text_consulted": False,
            "summary_wording_consulted": False,
            "superficial_wording_used_for_matching": False,
            "outcome_fields_consulted": False,
            "control_role_used_for_selection": False,
            "contradictory_role_used_for_ranking": False,
            "contradictory_example_retrieval_performed": False,
            "contradictory_example_owner": "transaction 88",
            "outcome_blind_reconstruction_performed": False,
            "outcome_blind_reconstruction_owner": "transaction 83",
            "numeric_similarity_score_computed": False,
            "knowledge_cutoff_frozen": True,
            "available_to_engine_at_cutoff_enforced": True,
            "ingest_cutoff_enforced": True,
            "action_creation_cutoff_enforced": True,
            "annotation_version_cutoff_enforced": True,
            "historical_event_time_precedes_current_packet": True,
            "runtime_ineligible_migrated_history_may_be_searched":
                True,
            "independence_groups_preserved": True,
            "correlated_analogues_multiply_weight": False,
            "creates_evidence": False,
            "source_evidence_mutated": False,
            "historical_lane_mutated": False,
            "live_lane_mutated": False,
            "calibration_promoted": False,
            "hidden_state_inferred": False,
            "formal_selection_inferred": False,
            "consent_inferred": False,
            "historian_output_cannot_upgrade_source_authority": True,
        }
        with self.store.connect() as c:
            c.execute(
                """
                INSERT INTO relational_regime_analogue_searches(
                    search_id,relation_id,current_episode_id,
                    knowledge_cutoff,match_policy,
                    current_signature_json,
                    source_manifest_sha256,results_json,
                    result_episode_ids_json,
                    independent_analogue_keys_json,
                    result_count,independent_analogue_count,
                    exact_match_count,compatible_match_count,
                    context_only_match_count,status,
                    search_fingerprint,note,metadata_json,
                    created_at
                ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                """,
                (
                    search_id,
                    relation_id,
                    current_episode_id,
                    knowledge_cutoff,
                    match_policy,
                    _json(current_signature),
                    source_manifest_sha256,
                    _json(results),
                    _json(result_episode_ids),
                    _json(independent_analogue_keys),
                    len(results),
                    len(independent_analogue_keys),
                    int(exact_match_count),
                    int(compatible_match_count),
                    int(context_only_match_count),
                    status,
                    search_fingerprint,
                    str(note or "").strip()[:8000],
                    _json(metadata),
                    now(),
                ),
            )
            self.store._audit(
                c,
                relation_id,
                "HISTORIAN_REGIME_ANALOGUES_RETRIEVED",
                "historian_regime_analogue_search",
                search_id,
                actor=actor,
                payload={
                    "current_episode_id": current_episode_id,
                    "result_count": len(results),
                    "independent_analogue_count":
                        len(independent_analogue_keys),
                    "status": status,
                    "numeric_similarity_score_computed": False,
                },
            )
            row = c.execute(
                """
                SELECT *
                FROM relational_regime_analogue_searches
                WHERE search_id=?
                """,
                (search_id,),
            ).fetchone()

        item = self._regime_analogue_item(row)
        verification = self.verify_regime_analogue_search(
            search_id
        )
        if not verification["ok"]:
            raise RuntimeError(
                REGIME_ANALOGUE_SEARCH_ERROR
                + ": regime analogue readback verification failed"
            )
        item["verification"] = verification
        item["deduplicated"] = False
        return item

    def list_regime_analogue_searches(
        self,
        relation_id: str,
        *,
        current_episode_id: str | None = None,
        limit: int = 200,
    ) -> list[dict[str, Any]]:
        self.store.get_relation(relation_id)
        where = ["relation_id=?"]
        args: list[Any] = [str(relation_id).strip()]
        if current_episode_id:
            where.append("current_episode_id=?")
            args.append(str(current_episode_id).strip())
        args.append(max(1, min(1000, int(limit))))
        with self.store.connect() as c:
            rows = c.execute(
                f"""
                SELECT *
                FROM relational_regime_analogue_searches
                WHERE {" AND ".join(where)}
                ORDER BY created_at DESC
                LIMIT ?
                """,
                tuple(args),
            ).fetchall()
        return [
            self._regime_analogue_item(row)
            for row in rows
        ]

    def verify_regime_analogue_search(
        self,
        search_id: str,
    ) -> dict[str, Any]:
        search_id = str(search_id or "").strip()
        with self.store.connect() as c:
            row = c.execute(
                """
                SELECT *
                FROM relational_regime_analogue_searches
                WHERE search_id=?
                """,
                (search_id,),
            ).fetchone()
        if row is None:
            return {
                "ok": False,
                "schema": REGIME_ANALOGUE_SEARCH_SCHEMA,
                "errors": ["missing_regime_analogue_search"],
            }
        item = self._regime_analogue_item(row)
        errors: list[str] = []
        try:
            expected_current, expected_results = (
                self._regime_analogue_candidates(
                    relation_id=item["relation_id"],
                    current_episode_id=
                        item["current_episode_id"],
                    knowledge_cutoff=
                        item["knowledge_cutoff"],
                )
            )
        except (KeyError, ValueError):
            return {
                "ok": False,
                "schema": REGIME_ANALOGUE_SEARCH_SCHEMA,
                "search_id": search_id,
                "errors": [
                    "regime_analogue_source_reconstruction_failed"
                ],
            }

        expected_episode_ids = [
            result["episode_id"]
            for result in expected_results
        ]
        expected_independent_keys = sorted(
            {
                str(result["independence_key"])
                for result in expected_results
            }
        )
        expected_exact_count = sum(
            result["match_class"]
            == "EXACT_RELEVANT_REGIME"
            for result in expected_results
        )
        expected_compatible_count = sum(
            result["match_class"]
            == "COMPATIBLE_RELEVANT_REGIME"
            for result in expected_results
        )
        expected_context_only_count = sum(
            result["match_class"]
            == "CONTEXT_ONLY_RELEVANT_REGIME"
            for result in expected_results
        )
        expected_status = (
            "REGIME_ANALOGUES_FOUND"
            if expected_results
            else "NO_REGIME_ANALOGUES_FOUND"
        )
        expected_source_hash = (
            self._regime_analogue_source_manifest_sha256(
                relation_id=item["relation_id"],
                current_signature=expected_current,
                results=expected_results,
            )
        )
        expected_policy = (
            "EXACT_CONTEXT_PLUS_EXPLICIT_DOMAIN_OVERLAP_"
            "WITHOUT_WORDING_OR_OUTCOME"
        )

        if item["current_signature"] != expected_current:
            errors.append("current_regime_signature_mismatch")
        if item["results"] != expected_results:
            errors.append("regime_analogue_results_mismatch")
        if item["result_episode_ids"] != expected_episode_ids:
            errors.append("regime_analogue_episode_ids_mismatch")
        if (
            item["independent_analogue_keys"]
            != expected_independent_keys
        ):
            errors.append(
                "independent_analogue_keys_mismatch"
            )
        if item["result_count"] != len(expected_results):
            errors.append("regime_analogue_result_count_mismatch")
        if (
            item["independent_analogue_count"]
            != len(expected_independent_keys)
        ):
            errors.append(
                "independent_analogue_count_mismatch"
            )
        if item["exact_match_count"] != expected_exact_count:
            errors.append("exact_regime_match_count_mismatch")
        if (
            item["compatible_match_count"]
            != expected_compatible_count
        ):
            errors.append(
                "compatible_regime_match_count_mismatch"
            )
        if (
            item["context_only_match_count"]
            != expected_context_only_count
        ):
            errors.append(
                "context_only_regime_match_count_mismatch"
            )
        if item["status"] != expected_status:
            errors.append("regime_analogue_status_mismatch")
        if item["match_policy"] != expected_policy:
            errors.append("regime_analogue_policy_mismatch")
        if (
            item["source_manifest_sha256"]
            != expected_source_hash
        ):
            errors.append(
                "regime_analogue_source_manifest_hash_mismatch"
            )

        expected_fingerprint = (
            self._regime_analogue_fingerprint(
                relation_id=item["relation_id"],
                current_episode_id=
                    item["current_episode_id"],
                knowledge_cutoff=item["knowledge_cutoff"],
                match_policy=expected_policy,
                current_signature=expected_current,
                source_manifest_sha256=expected_source_hash,
                results=expected_results,
                status=expected_status,
            )
        )
        if (
            item["search_fingerprint"]
            != expected_fingerprint
        ):
            errors.append(
                "regime_analogue_fingerprint_mismatch"
            )

        metadata = item.get("metadata") or {}
        required_false = (
            "message_text_consulted",
            "summary_wording_consulted",
            "superficial_wording_used_for_matching",
            "outcome_fields_consulted",
            "control_role_used_for_selection",
            "contradictory_role_used_for_ranking",
            "contradictory_example_retrieval_performed",
            "outcome_blind_reconstruction_performed",
            "numeric_similarity_score_computed",
            "correlated_analogues_multiply_weight",
            "creates_evidence",
            "source_evidence_mutated",
            "historical_lane_mutated",
            "live_lane_mutated",
            "calibration_promoted",
            "hidden_state_inferred",
            "formal_selection_inferred",
            "consent_inferred",
        )
        required_true = (
            "relevant_regime_match_performed",
            "exact_context_required",
            "explicit_domain_overlap_required_when_current_has_domains",
            "current_domain_unspecified_is_context_only",
            "knowledge_cutoff_frozen",
            "available_to_engine_at_cutoff_enforced",
            "ingest_cutoff_enforced",
            "action_creation_cutoff_enforced",
            "annotation_version_cutoff_enforced",
            "historical_event_time_precedes_current_packet",
            "runtime_ineligible_migrated_history_may_be_searched",
            "independence_groups_preserved",
            "historian_output_cannot_upgrade_source_authority",
        )
        if (
            metadata.get("source_cluster") != "RC7"
            or metadata.get("source_capability") != "CAP-086"
            or metadata.get("source_input")
            != "current regime + history"
            or metadata.get("trigger") != "current packet"
            or metadata.get("pattern_fixture") != "PAT-075"
            or any(
                metadata.get(key) is not False
                for key in required_false
            )
            or any(
                metadata.get(key) is not True
                for key in required_true
            )
            or metadata.get("contradictory_example_owner")
            != "transaction 88"
            or metadata.get(
                "outcome_blind_reconstruction_owner"
            ) != "transaction 83"
        ):
            errors.append(
                "regime_analogue_authority_boundary_mismatch"
            )

        return {
            "ok": not errors,
            "schema": REGIME_ANALOGUE_SEARCH_SCHEMA,
            "owner": "Historian/PatternEngine",
            "search_id": search_id,
            "relation_id": item["relation_id"],
            "current_episode_id":
                item["current_episode_id"],
            "knowledge_cutoff": item["knowledge_cutoff"],
            "status": item["status"],
            "errors": errors,
            "authority": {
                "relevant_regime_match_performed": True,
                "superficial_wording_used_for_matching": False,
                "outcome_fields_consulted": False,
                "control_role_used_for_selection": False,
                "contradictory_example_retrieval_performed":
                    False,
                "outcome_blind_reconstruction_performed":
                    False,
                "numeric_similarity_score_computed": False,
                "creates_evidence": False,
                "hidden_state_inferred": False,
                "consent_inferred": False,
                "formal_selection_inferred": False,
            },
        }

    @staticmethod
    def _historical_reconstruction_timestamp(
        value: Any,
    ) -> datetime.datetime:
        text = str(value or "").strip()
        if text.endswith(("Z", "z")):
            text = text[:-1] + "+00:00"
        try:
            parsed = datetime.datetime.fromisoformat(text)
        except (TypeError, ValueError) as exc:
            raise ValueError(
                OUTCOME_BLIND_RECONSTRUCTION_ERROR
                + ": invalid historical cutoff timestamp"
            ) from exc
        if parsed.tzinfo is None or parsed.utcoffset() is None:
            raise ValueError(
                OUTCOME_BLIND_RECONSTRUCTION_ERROR
                + ": historical cutoff must be timezone-aware"
            )
        return parsed.astimezone(datetime.timezone.utc)

    @classmethod
    def _historical_reconstruction_at_or_before(
        cls,
        value: Any,
        cutoff: str,
    ) -> bool:
        return (
            cls._historical_reconstruction_timestamp(value)
            <= cls._historical_reconstruction_timestamp(cutoff)
        )

    @staticmethod
    def _outcome_blind_reconstruction_item(
        row: Any,
    ) -> dict[str, Any]:
        item = dict(row)
        item["events"] = _decode(item.pop("events_json"), [])
        item["event_ids"] = _decode(
            item.pop("event_ids_json"),
            [],
        )
        item["text_payload_refs"] = _decode(
            item.pop("text_payload_refs_json"),
            [],
        )
        item["actions"] = _decode(
            item.pop("actions_json"),
            [],
        )
        item["annotation_versions"] = _decode(
            item.pop("annotation_versions_json"),
            [],
        )
        item["episodes"] = _decode(
            item.pop("episodes_json"),
            [],
        )
        item["metadata"] = _decode(
            item.pop("metadata_json"),
            {},
        )
        item["schema"] = OUTCOME_BLIND_RECONSTRUCTION_SCHEMA
        item["owner"] = "Historian/HistoricalDecoder"
        return item

    def _outcome_blind_source_state(
        self,
        *,
        relation_id: str,
        historical_cutoff: str,
    ) -> dict[str, Any]:
        with self.store.connect() as c:
            event_rows = c.execute(
                """
                SELECT * FROM evidence_events
                WHERE relation_id=?
                ORDER BY event_time,ingest_sequence,event_id
                """,
                (relation_id,),
            ).fetchall()
            text_rows = c.execute(
                """
                SELECT * FROM evidence_text_payloads
                WHERE relation_id=?
                ORDER BY created_at,text_payload_id
                """,
                (relation_id,),
            ).fetchall()
            action_rows = c.execute(
                """
                SELECT * FROM action_observations
                WHERE relation_id=?
                ORDER BY created_at,action_id
                """,
                (relation_id,),
            ).fetchall()
            annotation_rows = c.execute(
                """
                SELECT * FROM relational_episode_annotations
                WHERE relation_id=?
                ORDER BY episode_id,version,created_at
                """,
                (relation_id,),
            ).fetchall()

        eligible_rows = [
            row
            for row in event_rows
            if self._historical_reconstruction_at_or_before(
                row["event_time"],
                historical_cutoff,
            )
            and self._historical_reconstruction_at_or_before(
                row["available_to_engine_at"],
                historical_cutoff,
            )
            and self._historical_reconstruction_at_or_before(
                row["ingested_at"],
                historical_cutoff,
            )
        ]
        eligible_event_ids = {
            str(row["event_id"])
            for row in eligible_rows
        }
        eligible_episode_ids = {
            str(row["episode_id"] or row["event_id"])
            for row in eligible_rows
        }

        events: list[dict[str, Any]] = []
        for row in eligible_rows:
            item = dict(row)
            item["ingest_sequence"] = int(item["ingest_sequence"])
            item["runtime_eligible"] = bool(item["runtime_eligible"])
            item["causal_parent_ids"] = _decode(
                item.pop("causal_parent_ids_json"),
                [],
            )
            item["coverage"] = _decode(
                item.pop("coverage_json"),
                {},
            )
            item["source_cursor"] = _decode(
                item.pop("source_cursor_json"),
                {},
            )
            item["metadata"] = _decode(
                item.pop("metadata_json"),
                {},
            )
            events.append(item)

        text_payload_refs: list[dict[str, Any]] = []
        for row in text_rows:
            if str(row["event_id"]) not in eligible_event_ids:
                continue
            if not self._historical_reconstruction_at_or_before(
                row["created_at"],
                historical_cutoff,
            ):
                continue
            text_payload_refs.append(
                {
                    "text_payload_id": str(row["text_payload_id"]),
                    "event_id": str(row["event_id"]),
                    "raw_text_sha256": str(row["raw_text_sha256"]),
                    "utf8_byte_length": int(row["utf8_byte_length"]),
                    "character_length": int(row["character_length"]),
                    "content_origin": str(row["content_origin"]),
                    "source_encoding": str(row["source_encoding"]),
                    "normalized_text_sha256": (
                        str(row["normalized_text_sha256"])
                        if row["normalized_text_sha256"]
                        else None
                    ),
                    "normalization_schema": (
                        str(row["normalization_schema"])
                        if row["normalization_schema"]
                        else None
                    ),
                    "created_at": str(row["created_at"]),
                }
            )

        actions: list[dict[str, Any]] = []
        actions_by_event: dict[str, list[str]] = defaultdict(list)
        for row in action_rows:
            event_id = str(row["event_id"])
            if event_id not in eligible_event_ids:
                continue
            if not self._historical_reconstruction_at_or_before(
                row["created_at"],
                historical_cutoff,
            ):
                continue
            item = dict(row)
            item["metadata"] = _decode(
                item.pop("metadata_json"),
                {},
            )
            actions.append(item)
            actions_by_event[event_id].append(str(row["action_id"]))

        latest_annotations: dict[str, Any] = {}
        for row in annotation_rows:
            episode_id = str(row["episode_id"])
            if episode_id not in eligible_episode_ids:
                continue
            if not self._historical_reconstruction_at_or_before(
                row["created_at"],
                historical_cutoff,
            ):
                continue
            prior = latest_annotations.get(episode_id)
            if (
                prior is None
                or int(row["version"]) > int(prior["version"])
            ):
                latest_annotations[episode_id] = row

        annotation_versions: list[dict[str, Any]] = []
        annotation_by_episode: dict[str, dict[str, Any]] = {}
        for episode_id in sorted(latest_annotations):
            item = self._annotation(latest_annotations[episode_id])
            item.pop("active", None)
            item["selected_at_cutoff"] = True
            annotation_versions.append(item)
            annotation_by_episode[episode_id] = item

        episode_build: dict[str, dict[str, Any]] = {}
        for event in events:
            episode_id = str(
                event.get("episode_id") or event["event_id"]
            )
            episode = episode_build.setdefault(
                episode_id,
                {
                    "episode_id": episode_id,
                    "event_ids": [],
                    "action_ids": [],
                    "source_anchors": [],
                    "channels": set(),
                    "modalities": set(),
                    "first_event_time": None,
                    "last_event_time": None,
                },
            )
            episode["event_ids"].append(str(event["event_id"]))
            episode["action_ids"].extend(
                actions_by_event.get(str(event["event_id"]), [])
            )
            episode["source_anchors"].append(
                {
                    "source_kind": str(event["source_kind"]),
                    "source_ref": str(event["source_ref"]),
                    "source_revision_id": str(
                        event["source_revision_id"]
                    ),
                    "evidence_unit_id": str(
                        event["evidence_unit_id"]
                    ),
                }
            )
            if event.get("channel"):
                episode["channels"].add(str(event["channel"]))
            episode["modalities"].add(str(event["modality"]))
            event_time = str(event["event_time"])
            if episode["first_event_time"] is None:
                episode["first_event_time"] = event_time
            episode["last_event_time"] = event_time

        episodes: list[dict[str, Any]] = []
        for episode_id in sorted(
            episode_build,
            key=lambda key: (
                episode_build[key]["first_event_time"] or "",
                key,
            ),
        ):
            episode = episode_build[episode_id]
            episodes.append(
                {
                    "episode_id": episode_id,
                    "event_ids": list(episode["event_ids"]),
                    "action_ids": sorted(
                        set(episode["action_ids"])
                    ),
                    "source_anchors": sorted(
                        episode["source_anchors"],
                        key=lambda anchor: (
                            anchor["source_kind"],
                            anchor["source_ref"],
                            anchor["source_revision_id"],
                            anchor["evidence_unit_id"],
                        ),
                    ),
                    "channels": sorted(episode["channels"]),
                    "modalities": sorted(episode["modalities"]),
                    "first_event_time": episode["first_event_time"],
                    "last_event_time": episode["last_event_time"],
                    "annotation": annotation_by_episode.get(
                        episode_id
                    ),
                }
            )

        return {
            "events": events,
            "event_ids": [
                str(event["event_id"])
                for event in events
            ],
            "text_payload_refs": text_payload_refs,
            "actions": actions,
            "annotation_versions": annotation_versions,
            "episodes": episodes,
        }

    @staticmethod
    def _outcome_blind_source_manifest_sha256(
        *,
        relation_id: str,
        historical_cutoff: str,
        decoder_policy: str,
        source_state: dict[str, Any],
    ) -> str:
        payload = {
            "relation_id": relation_id,
            "historical_cutoff": historical_cutoff,
            "decoder_policy": decoder_policy,
            "source_state": source_state,
        }
        return hashlib.sha256(
            _json(payload).encode("utf-8")
        ).hexdigest()

    @staticmethod
    def _outcome_blind_reconstruction_fingerprint(
        *,
        relation_id: str,
        historical_cutoff: str,
        decoder_policy: str,
        source_manifest_sha256: str,
        source_state: dict[str, Any],
        status: str,
    ) -> str:
        payload = {
            "relation_id": relation_id,
            "historical_cutoff": historical_cutoff,
            "decoder_policy": decoder_policy,
            "source_manifest_sha256":
                source_manifest_sha256,
            "source_state": source_state,
            "status": status,
        }
        return hashlib.sha256(
            _json(payload).encode("utf-8")
        ).hexdigest()

    def reconstruct_outcome_blind_history(
        self,
        *,
        relation_id: str,
        historical_cutoff: str,
        note: str = "",
        actor: str = "system",
    ) -> dict[str, Any]:
        relation_id = str(relation_id or "").strip()
        historical_cutoff = str(
            historical_cutoff or ""
        ).strip()
        if not relation_id or not historical_cutoff:
            raise ValueError(
                OUTCOME_BLIND_RECONSTRUCTION_ERROR
                + ": relation_id and historical_cutoff are required"
            )
        relation = self.store.get_relation(relation_id)
        cutoff_dt = self._historical_reconstruction_timestamp(
            historical_cutoff
        )
        historical_cutoff = cutoff_dt.isoformat()
        decoder_policy = (
            "CURRENT_NATIVE_DECODER_OVER_FROZEN_"
            "BITEMPORAL_HISTORY_V1"
        )
        source_state = self._outcome_blind_source_state(
            relation_id=relation_id,
            historical_cutoff=historical_cutoff,
        )
        status = (
            "HISTORICAL_RECONSTRUCTION_AVAILABLE"
            if source_state["events"]
            else "NO_HISTORICAL_EVIDENCE_AT_CUTOFF"
        )
        source_manifest_sha256 = (
            self._outcome_blind_source_manifest_sha256(
                relation_id=relation_id,
                historical_cutoff=historical_cutoff,
                decoder_policy=decoder_policy,
                source_state=source_state,
            )
        )

        with self.store.connect() as c:
            existing_rows = c.execute(
                """
                SELECT *
                FROM relational_outcome_blind_reconstructions
                WHERE relation_id=?
                  AND historical_cutoff=?
                  AND decoder_policy=?
                  AND source_manifest_sha256=?
                ORDER BY created_at ASC
                """,
                (
                    relation_id,
                    historical_cutoff,
                    decoder_policy,
                    source_manifest_sha256,
                ),
            ).fetchall()
        for row in existing_rows:
            item = self._outcome_blind_reconstruction_item(row)
            verification = (
                self.verify_outcome_blind_reconstruction(
                    item["reconstruction_id"]
                )
            )
            if not verification["ok"]:
                raise RuntimeError(
                    OUTCOME_BLIND_RECONSTRUCTION_ERROR
                    + ": existing historical reconstruction "
                    "readback verification failed"
                )
            item["verification"] = verification
            item["deduplicated"] = True
            return item

        reconstruction_id = (
            "rel-historical-reconstruction-"
            + uuid.uuid4().hex
        )
        fingerprint = (
            self._outcome_blind_reconstruction_fingerprint(
                relation_id=relation_id,
                historical_cutoff=historical_cutoff,
                decoder_policy=decoder_policy,
                source_manifest_sha256=source_manifest_sha256,
                source_state=source_state,
                status=status,
            )
        )
        metadata = {
            "source_cluster": "C05/C06",
            "source_capability": "CAP-087",
            "source_contract_class": "IMPLICIT-CONTRACT",
            "trigger": "historical request",
            "source_input":
                "historical source + bitemporal cutoff",
            "current_decoder_projection_used": True,
            "decoder_architecture_version":
                relation.get("architecture_version"),
            "decoder_model_epoch": relation.get("model_epoch"),
            "event_time_cutoff_enforced": True,
            "available_to_engine_at_cutoff_enforced": True,
            "ingest_cutoff_enforced": True,
            "action_creation_cutoff_enforced": True,
            "annotation_version_cutoff_enforced": True,
            "post_cutoff_event_time_consulted": False,
            "post_cutoff_availability_consulted": False,
            "post_cutoff_ingest_consulted": False,
            "forecast_outcome_tables_consulted": False,
            "live_snapshots_consulted": False,
            "future_relationship_state_consulted": False,
            "outcome_fields_consulted": False,
            "hindsight_inference_performed": False,
            "raw_text_copied_into_receipt": False,
            "source_text_referenced_by_hash": True,
            "runtime_ineligible_migrated_history_may_be_reconstructed":
                True,
            "source_bounded_partial_history_assessed": False,
            "source_bounded_partial_history_owner":
                "transaction 84",
            "late_source_addendum_performed": False,
            "late_source_addendum_owner": "transaction 86",
            "creates_evidence": False,
            "source_evidence_mutated": False,
            "historical_lane_mutated": False,
            "live_lane_mutated": False,
            "calibration_promoted": False,
            "forecast_rewritten": False,
            "hidden_state_inferred": False,
            "formal_selection_inferred": False,
            "consent_inferred": False,
            "historian_output_cannot_upgrade_source_authority": True,
        }
        with self.store.connect() as c:
            c.execute(
                """
                INSERT INTO relational_outcome_blind_reconstructions(
                    reconstruction_id,relation_id,historical_cutoff,
                    decoder_policy,source_manifest_sha256,
                    events_json,event_ids_json,text_payload_refs_json,
                    actions_json,annotation_versions_json,
                    episodes_json,event_count,text_payload_count,
                    action_count,episode_count,status,
                    reconstruction_fingerprint,note,metadata_json,
                    created_at
                ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                """,
                (
                    reconstruction_id,
                    relation_id,
                    historical_cutoff,
                    decoder_policy,
                    source_manifest_sha256,
                    _json(source_state["events"]),
                    _json(source_state["event_ids"]),
                    _json(source_state["text_payload_refs"]),
                    _json(source_state["actions"]),
                    _json(source_state["annotation_versions"]),
                    _json(source_state["episodes"]),
                    len(source_state["events"]),
                    len(source_state["text_payload_refs"]),
                    len(source_state["actions"]),
                    len(source_state["episodes"]),
                    status,
                    fingerprint,
                    str(note or "").strip()[:8000],
                    _json(metadata),
                    now(),
                ),
            )
            self.store._audit(
                c,
                relation_id,
                "HISTORIAN_OUTCOME_BLIND_HISTORY_RECONSTRUCTED",
                "historian_outcome_blind_reconstruction",
                reconstruction_id,
                actor=actor,
                payload={
                    "historical_cutoff": historical_cutoff,
                    "event_count": len(source_state["events"]),
                    "episode_count": len(source_state["episodes"]),
                    "status": status,
                    "outcome_fields_consulted": False,
                    "live_lane_mutated": False,
                },
            )
            row = c.execute(
                """
                SELECT *
                FROM relational_outcome_blind_reconstructions
                WHERE reconstruction_id=?
                """,
                (reconstruction_id,),
            ).fetchone()

        item = self._outcome_blind_reconstruction_item(row)
        verification = self.verify_outcome_blind_reconstruction(
            reconstruction_id
        )
        if not verification["ok"]:
            raise RuntimeError(
                OUTCOME_BLIND_RECONSTRUCTION_ERROR
                + ": historical reconstruction readback "
                "verification failed"
            )
        item["verification"] = verification
        item["deduplicated"] = False
        return item

    def list_outcome_blind_reconstructions(
        self,
        relation_id: str,
        *,
        historical_cutoff: str | None = None,
        limit: int = 200,
    ) -> list[dict[str, Any]]:
        self.store.get_relation(relation_id)
        where = ["relation_id=?"]
        args: list[Any] = [str(relation_id).strip()]
        if historical_cutoff:
            cutoff = (
                self._historical_reconstruction_timestamp(
                    historical_cutoff
                ).isoformat()
            )
            where.append("historical_cutoff=?")
            args.append(cutoff)
        args.append(max(1, min(1000, int(limit))))
        with self.store.connect() as c:
            rows = c.execute(
                f"""
                SELECT *
                FROM relational_outcome_blind_reconstructions
                WHERE {" AND ".join(where)}
                ORDER BY historical_cutoff DESC,created_at DESC
                LIMIT ?
                """,
                tuple(args),
            ).fetchall()
        return [
            self._outcome_blind_reconstruction_item(row)
            for row in rows
        ]

    def verify_outcome_blind_reconstruction(
        self,
        reconstruction_id: str,
    ) -> dict[str, Any]:
        reconstruction_id = str(
            reconstruction_id or ""
        ).strip()
        with self.store.connect() as c:
            row = c.execute(
                """
                SELECT *
                FROM relational_outcome_blind_reconstructions
                WHERE reconstruction_id=?
                """,
                (reconstruction_id,),
            ).fetchone()
        if row is None:
            return {
                "ok": False,
                "schema": OUTCOME_BLIND_RECONSTRUCTION_SCHEMA,
                "errors": [
                    "missing_outcome_blind_historical_reconstruction"
                ],
            }

        item = self._outcome_blind_reconstruction_item(row)
        errors: list[str] = []
        try:
            source_state = self._outcome_blind_source_state(
                relation_id=item["relation_id"],
                historical_cutoff=item["historical_cutoff"],
            )
        except ValueError:
            return {
                "ok": False,
                "schema": OUTCOME_BLIND_RECONSTRUCTION_SCHEMA,
                "reconstruction_id": reconstruction_id,
                "errors": [
                    "historical_source_reconstruction_failed"
                ],
            }

        expected_status = (
            "HISTORICAL_RECONSTRUCTION_AVAILABLE"
            if source_state["events"]
            else "NO_HISTORICAL_EVIDENCE_AT_CUTOFF"
        )
        expected_source_hash = (
            self._outcome_blind_source_manifest_sha256(
                relation_id=item["relation_id"],
                historical_cutoff=item["historical_cutoff"],
                decoder_policy=item["decoder_policy"],
                source_state=source_state,
            )
        )
        persisted_state = {
            "events": item["events"],
            "event_ids": item["event_ids"],
            "text_payload_refs": item["text_payload_refs"],
            "actions": item["actions"],
            "annotation_versions": item["annotation_versions"],
            "episodes": item["episodes"],
        }
        if persisted_state != source_state:
            errors.append(
                "outcome_blind_reconstruction_state_mismatch"
            )
        if item["source_manifest_sha256"] != expected_source_hash:
            errors.append(
                "outcome_blind_source_manifest_hash_mismatch"
            )
        if item["event_count"] != len(source_state["events"]):
            errors.append(
                "outcome_blind_event_count_mismatch"
            )
        if (
            item["text_payload_count"]
            != len(source_state["text_payload_refs"])
        ):
            errors.append(
                "outcome_blind_text_payload_count_mismatch"
            )
        if item["action_count"] != len(source_state["actions"]):
            errors.append(
                "outcome_blind_action_count_mismatch"
            )
        if item["episode_count"] != len(source_state["episodes"]):
            errors.append(
                "outcome_blind_episode_count_mismatch"
            )
        if item["status"] != expected_status:
            errors.append(
                "outcome_blind_status_mismatch"
            )
        expected_policy = (
            "CURRENT_NATIVE_DECODER_OVER_FROZEN_"
            "BITEMPORAL_HISTORY_V1"
        )
        if item["decoder_policy"] != expected_policy:
            errors.append(
                "outcome_blind_decoder_policy_mismatch"
            )

        expected_fingerprint = (
            self._outcome_blind_reconstruction_fingerprint(
                relation_id=item["relation_id"],
                historical_cutoff=item["historical_cutoff"],
                decoder_policy=expected_policy,
                source_manifest_sha256=expected_source_hash,
                source_state=source_state,
                status=expected_status,
            )
        )
        if (
            item["reconstruction_fingerprint"]
            != expected_fingerprint
        ):
            errors.append(
                "outcome_blind_reconstruction_fingerprint_mismatch"
            )

        metadata = item.get("metadata") or {}
        required_false = (
            "post_cutoff_event_time_consulted",
            "post_cutoff_availability_consulted",
            "post_cutoff_ingest_consulted",
            "forecast_outcome_tables_consulted",
            "live_snapshots_consulted",
            "future_relationship_state_consulted",
            "outcome_fields_consulted",
            "hindsight_inference_performed",
            "raw_text_copied_into_receipt",
            "source_bounded_partial_history_assessed",
            "late_source_addendum_performed",
            "creates_evidence",
            "source_evidence_mutated",
            "historical_lane_mutated",
            "live_lane_mutated",
            "calibration_promoted",
            "forecast_rewritten",
            "hidden_state_inferred",
            "formal_selection_inferred",
            "consent_inferred",
        )
        required_true = (
            "current_decoder_projection_used",
            "event_time_cutoff_enforced",
            "available_to_engine_at_cutoff_enforced",
            "ingest_cutoff_enforced",
            "action_creation_cutoff_enforced",
            "annotation_version_cutoff_enforced",
            "source_text_referenced_by_hash",
            "runtime_ineligible_migrated_history_may_be_reconstructed",
            "historian_output_cannot_upgrade_source_authority",
        )
        if (
            metadata.get("source_cluster") != "C05/C06"
            or metadata.get("source_capability") != "CAP-087"
            or metadata.get("source_contract_class")
            != "IMPLICIT-CONTRACT"
            or metadata.get("trigger") != "historical request"
            or metadata.get("source_input")
            != "historical source + bitemporal cutoff"
            or any(
                metadata.get(key) is not False
                for key in required_false
            )
            or any(
                metadata.get(key) is not True
                for key in required_true
            )
            or metadata.get(
                "source_bounded_partial_history_owner"
            ) != "transaction 84"
            or metadata.get("late_source_addendum_owner")
            != "transaction 86"
        ):
            errors.append(
                "outcome_blind_authority_boundary_mismatch"
            )

        return {
            "ok": not errors,
            "schema": OUTCOME_BLIND_RECONSTRUCTION_SCHEMA,
            "owner": "Historian/HistoricalDecoder",
            "reconstruction_id": reconstruction_id,
            "relation_id": item["relation_id"],
            "historical_cutoff": item["historical_cutoff"],
            "status": item["status"],
            "errors": errors,
            "authority": {
                "current_decoder_projection_used": True,
                "outcome_fields_consulted": False,
                "hindsight_inference_performed": False,
                "forecast_outcome_tables_consulted": False,
                "live_snapshots_consulted": False,
                "creates_evidence": False,
                "historical_lane_mutated": False,
                "live_lane_mutated": False,
                "hidden_state_inferred": False,
                "consent_inferred": False,
                "formal_selection_inferred": False,
            },
        }

    @staticmethod
    def _source_bounded_history_item(
        row: Any,
    ) -> dict[str, Any]:
        item = dict(row)
        item["source_horizon"] = _decode(
            item.pop("source_horizon_json"),
            {},
        )
        item["coverage_summary"] = _decode(
            item.pop("coverage_summary_json"),
            {},
        )
        item["known_coverage_keys"] = _decode(
            item.pop("known_coverage_keys_json"),
            [],
        )
        item["bounded_coverage_keys"] = _decode(
            item.pop("bounded_coverage_keys_json"),
            [],
        )
        item["events_without_coverage"] = _decode(
            item.pop("events_without_coverage_json"),
            [],
        )
        item["metadata"] = _decode(
            item.pop("metadata_json"),
            {},
        )
        item["schema"] = SOURCE_BOUNDED_HISTORY_SCHEMA
        item["owner"] = "Historian/HistoricalDecoder"
        return item

    @staticmethod
    def _coverage_value_is_known(value: Any) -> bool:
        if value is None or value is False:
            return False
        if isinstance(value, str):
            return value.strip().lower() not in {
                "",
                "unknown",
                "unavailable",
                "not_observed",
                "not-observed",
                "missing",
            }
        return True

    def _source_bounded_history_projection(
        self,
        reconstruction: dict[str, Any],
    ) -> dict[str, Any]:
        events = list(reconstruction.get("events") or [])
        event_count = len(events)
        coverage_rows: dict[str, dict[str, Any]] = {}
        events_without_coverage: list[str] = []
        source_anchors: set[tuple[str, str, str, str]] = set()
        channels: set[str] = set()
        modalities: set[str] = set()
        ingest_sequences: list[int] = []
        event_times: list[str] = []

        for event in events:
            event_id = str(event.get("event_id") or "")
            coverage = event.get("coverage")
            if not isinstance(coverage, dict) or not coverage:
                if event_id:
                    events_without_coverage.append(event_id)
                coverage = {}

            for key, value in coverage.items():
                clean_key = str(key)
                row = coverage_rows.setdefault(
                    clean_key,
                    {
                        "reported_in_events": 0,
                        "known_or_present": 0,
                        "explicit_unknown_or_unavailable": 0,
                        "not_declared_in_events": 0,
                    },
                )
                row["reported_in_events"] += 1
                if self._coverage_value_is_known(value):
                    row["known_or_present"] += 1
                else:
                    row["explicit_unknown_or_unavailable"] += 1

            source_anchors.add(
                (
                    str(event.get("source_kind") or ""),
                    str(event.get("source_ref") or ""),
                    str(event.get("source_revision_id") or ""),
                    str(event.get("evidence_unit_id") or ""),
                )
            )
            if event.get("channel"):
                channels.add(str(event["channel"]))
            if event.get("modality"):
                modalities.add(str(event["modality"]))
            if event.get("ingest_sequence") is not None:
                ingest_sequences.append(
                    int(event["ingest_sequence"])
                )
            if event.get("event_time"):
                event_times.append(str(event["event_time"]))

        for row in coverage_rows.values():
            row["not_declared_in_events"] = (
                event_count - int(row["reported_in_events"])
            )

        known_coverage_keys = sorted(
            key
            for key, row in coverage_rows.items()
            if row["known_or_present"] > 0
            and row["explicit_unknown_or_unavailable"] == 0
            and row["not_declared_in_events"] == 0
        )
        bounded_coverage_keys = sorted(
            key
            for key, row in coverage_rows.items()
            if row["explicit_unknown_or_unavailable"] > 0
            or row["not_declared_in_events"] > 0
        )

        if not events:
            status = "NO_HISTORICAL_SOURCE_AT_CUTOFF"
        elif not coverage_rows:
            status = "SOURCE_BOUNDED_COVERAGE_UNSPECIFIED"
        elif bounded_coverage_keys or events_without_coverage:
            status = "SOURCE_BOUNDED_PARTIAL_HISTORY"
        else:
            status = "SOURCE_BOUNDED_AVAILABLE_HISTORY"

        source_horizon = {
            "historical_cutoff":
                reconstruction.get("historical_cutoff"),
            "first_event_time": (
                min(event_times) if event_times else None
            ),
            "last_event_time": (
                max(event_times) if event_times else None
            ),
            "first_ingest_sequence": (
                min(ingest_sequences)
                if ingest_sequences
                else None
            ),
            "last_ingest_sequence": (
                max(ingest_sequences)
                if ingest_sequences
                else None
            ),
            "event_count": event_count,
            "source_anchor_count": len(source_anchors),
            "source_anchors": [
                {
                    "source_kind": anchor[0],
                    "source_ref": anchor[1],
                    "source_revision_id": anchor[2],
                    "evidence_unit_id": anchor[3],
                }
                for anchor in sorted(source_anchors)
            ],
            "channels": sorted(channels),
            "modalities": sorted(modalities),
        }
        return {
            "source_horizon": source_horizon,
            "coverage_summary": {
                key: coverage_rows[key]
                for key in sorted(coverage_rows)
            },
            "known_coverage_keys": known_coverage_keys,
            "bounded_coverage_keys": bounded_coverage_keys,
            "events_without_coverage":
                sorted(events_without_coverage),
            "event_count": event_count,
            "coverage_declared_event_count": (
                event_count - len(events_without_coverage)
            ),
            "status": status,
        }

    @staticmethod
    def _source_bounded_history_fingerprint(
        *,
        relation_id: str,
        reconstruction_id: str,
        historical_cutoff: str,
        reconstruction_fingerprint: str,
        coverage_policy: str,
        projection: dict[str, Any],
    ) -> str:
        payload = {
            "relation_id": relation_id,
            "reconstruction_id": reconstruction_id,
            "historical_cutoff": historical_cutoff,
            "reconstruction_fingerprint":
                reconstruction_fingerprint,
            "coverage_policy": coverage_policy,
            "projection": projection,
        }
        return hashlib.sha256(
            _json(payload).encode("utf-8")
        ).hexdigest()

    def assess_source_bounded_history(
        self,
        *,
        relation_id: str,
        reconstruction_id: str,
        note: str = "",
        actor: str = "system",
    ) -> dict[str, Any]:
        relation_id = str(relation_id or "").strip()
        reconstruction_id = str(
            reconstruction_id or ""
        ).strip()
        if not relation_id or not reconstruction_id:
            raise ValueError(
                SOURCE_BOUNDED_HISTORY_ERROR
                + ": relation_id and reconstruction_id are required"
            )
        self.store.get_relation(relation_id)
        with self.store.connect() as c:
            reconstruction_row = c.execute(
                """
                SELECT *
                FROM relational_outcome_blind_reconstructions
                WHERE reconstruction_id=? AND relation_id=?
                """,
                (reconstruction_id, relation_id),
            ).fetchone()
        if reconstruction_row is None:
            raise KeyError(reconstruction_id)

        reconstruction = (
            self._outcome_blind_reconstruction_item(
                reconstruction_row
            )
        )
        reconstruction_verification = (
            self.verify_outcome_blind_reconstruction(
                reconstruction_id
            )
        )
        if not reconstruction_verification["ok"]:
            raise RuntimeError(
                SOURCE_BOUNDED_HISTORY_ERROR
                + ": source reconstruction verification failed"
            )

        coverage_policy = (
            "AVAILABLE_SOURCE_PLUS_DECLARED_COVERAGE_"
            "WITHOUT_MISSING_AS_NEGATIVE_V1"
        )
        projection = self._source_bounded_history_projection(
            reconstruction
        )
        assessment_fingerprint = (
            self._source_bounded_history_fingerprint(
                relation_id=relation_id,
                reconstruction_id=reconstruction_id,
                historical_cutoff=
                    reconstruction["historical_cutoff"],
                reconstruction_fingerprint=
                    reconstruction["reconstruction_fingerprint"],
                coverage_policy=coverage_policy,
                projection=projection,
            )
        )

        with self.store.connect() as c:
            existing_rows = c.execute(
                """
                SELECT *
                FROM relational_source_bounded_history_assessments
                WHERE relation_id=?
                  AND reconstruction_id=?
                  AND reconstruction_fingerprint=?
                  AND coverage_policy=?
                ORDER BY created_at ASC
                """,
                (
                    relation_id,
                    reconstruction_id,
                    reconstruction["reconstruction_fingerprint"],
                    coverage_policy,
                ),
            ).fetchall()
        for existing in existing_rows:
            item = self._source_bounded_history_item(existing)
            verification = self.verify_source_bounded_history(
                item["assessment_id"]
            )
            if not verification["ok"]:
                raise RuntimeError(
                    SOURCE_BOUNDED_HISTORY_ERROR
                    + ": existing source-bounded history "
                    "readback verification failed"
                )
            if (
                item["assessment_fingerprint"]
                == assessment_fingerprint
            ):
                item["verification"] = verification
                item["deduplicated"] = True
                return item

        assessment_id = (
            "rel-source-bounded-history-"
            + uuid.uuid4().hex
        )
        metadata = {
            "source_cluster": "C05",
            "source_capability": "CAP-088",
            "source_contract_class": "IMPLICIT-CONTRACT",
            "trigger": "incomplete historical source",
            "source_input": "available source + coverage",
            "source_reconstruction_schema":
                OUTCOME_BLIND_RECONSTRUCTION_SCHEMA,
            "source_reconstruction_verified": True,
            "available_source_only": True,
            "source_horizon_preserved": True,
            "coverage_declarations_preserved": True,
            "missing_coverage_preserved_as_unknown": True,
            "missing_coverage_counted_as_negative_evidence": False,
            "undeclared_coverage_inferred_present": False,
            "undeclared_coverage_inferred_absent": False,
            "global_completeness_asserted": False,
            "source_bounded_available_status_means_complete":
                False,
            "historical_wall_recomputed": False,
            "sampling_bias_assessed": False,
            "sampling_bias_owner": "transaction 87",
            "historical_live_lane_isolation_assessed": False,
            "historical_live_lane_isolation_owner":
                "transaction 85",
            "late_source_addendum_performed": False,
            "late_source_addendum_owner": "transaction 86",
            "creates_evidence": False,
            "source_evidence_mutated": False,
            "historical_lane_mutated": False,
            "live_lane_mutated": False,
            "calibration_promoted": False,
            "hidden_state_inferred": False,
            "formal_selection_inferred": False,
            "consent_inferred": False,
            "historian_output_cannot_upgrade_source_authority":
                True,
        }
        with self.store.connect() as c:
            c.execute(
                """
                INSERT INTO relational_source_bounded_history_assessments(
                    assessment_id,relation_id,reconstruction_id,
                    historical_cutoff,reconstruction_fingerprint,
                    coverage_policy,source_horizon_json,
                    coverage_summary_json,known_coverage_keys_json,
                    bounded_coverage_keys_json,
                    events_without_coverage_json,event_count,
                    coverage_declared_event_count,status,
                    assessment_fingerprint,note,metadata_json,
                    created_at
                ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                """,
                (
                    assessment_id,
                    relation_id,
                    reconstruction_id,
                    reconstruction["historical_cutoff"],
                    reconstruction["reconstruction_fingerprint"],
                    coverage_policy,
                    _json(projection["source_horizon"]),
                    _json(projection["coverage_summary"]),
                    _json(projection["known_coverage_keys"]),
                    _json(projection["bounded_coverage_keys"]),
                    _json(
                        projection["events_without_coverage"]
                    ),
                    projection["event_count"],
                    projection[
                        "coverage_declared_event_count"
                    ],
                    projection["status"],
                    assessment_fingerprint,
                    str(note or "").strip()[:8000],
                    _json(metadata),
                    now(),
                ),
            )
            self.store._audit(
                c,
                relation_id,
                "HISTORIAN_SOURCE_BOUNDED_HISTORY_ASSESSED",
                "historian_source_bounded_history",
                assessment_id,
                actor=actor,
                payload={
                    "reconstruction_id": reconstruction_id,
                    "historical_cutoff":
                        reconstruction["historical_cutoff"],
                    "status": projection["status"],
                    "bounded_coverage_keys":
                        projection["bounded_coverage_keys"],
                    "events_without_coverage":
                        projection["events_without_coverage"],
                    "missing_as_negative": False,
                },
            )
            row = c.execute(
                """
                SELECT *
                FROM relational_source_bounded_history_assessments
                WHERE assessment_id=?
                """,
                (assessment_id,),
            ).fetchone()

        item = self._source_bounded_history_item(row)
        verification = self.verify_source_bounded_history(
            assessment_id
        )
        if not verification["ok"]:
            raise RuntimeError(
                SOURCE_BOUNDED_HISTORY_ERROR
                + ": source-bounded history readback "
                "verification failed"
            )
        item["verification"] = verification
        item["deduplicated"] = False
        return item

    def list_source_bounded_history_assessments(
        self,
        relation_id: str,
        *,
        reconstruction_id: str | None = None,
        limit: int = 200,
    ) -> list[dict[str, Any]]:
        self.store.get_relation(relation_id)
        where = ["relation_id=?"]
        args: list[Any] = [str(relation_id).strip()]
        if reconstruction_id:
            where.append("reconstruction_id=?")
            args.append(str(reconstruction_id).strip())
        args.append(max(1, min(1000, int(limit))))
        with self.store.connect() as c:
            rows = c.execute(
                f"""
                SELECT *
                FROM relational_source_bounded_history_assessments
                WHERE {" AND ".join(where)}
                ORDER BY historical_cutoff DESC,created_at DESC
                LIMIT ?
                """,
                tuple(args),
            ).fetchall()
        return [
            self._source_bounded_history_item(row)
            for row in rows
        ]

    def verify_source_bounded_history(
        self,
        assessment_id: str,
    ) -> dict[str, Any]:
        assessment_id = str(assessment_id or "").strip()
        with self.store.connect() as c:
            row = c.execute(
                """
                SELECT *
                FROM relational_source_bounded_history_assessments
                WHERE assessment_id=?
                """,
                (assessment_id,),
            ).fetchone()
        if row is None:
            return {
                "ok": False,
                "schema": SOURCE_BOUNDED_HISTORY_SCHEMA,
                "errors": ["missing_source_bounded_history"],
            }
        item = self._source_bounded_history_item(row)
        errors: list[str] = []

        with self.store.connect() as c:
            reconstruction_row = c.execute(
                """
                SELECT *
                FROM relational_outcome_blind_reconstructions
                WHERE reconstruction_id=? AND relation_id=?
                """,
                (
                    item["reconstruction_id"],
                    item["relation_id"],
                ),
            ).fetchone()
        if reconstruction_row is None:
            return {
                "ok": False,
                "schema": SOURCE_BOUNDED_HISTORY_SCHEMA,
                "assessment_id": assessment_id,
                "errors": [
                    "source_reconstruction_missing"
                ],
            }

        reconstruction = (
            self._outcome_blind_reconstruction_item(
                reconstruction_row
            )
        )
        reconstruction_verification = (
            self.verify_outcome_blind_reconstruction(
                item["reconstruction_id"]
            )
        )
        if not reconstruction_verification["ok"]:
            errors.append(
                "source_reconstruction_verification_failed"
            )

        projection = self._source_bounded_history_projection(
            reconstruction
        )
        expected_policy = (
            "AVAILABLE_SOURCE_PLUS_DECLARED_COVERAGE_"
            "WITHOUT_MISSING_AS_NEGATIVE_V1"
        )
        if (
            item["historical_cutoff"]
            != reconstruction["historical_cutoff"]
        ):
            errors.append(
                "source_bounded_historical_cutoff_mismatch"
            )
        if (
            item["reconstruction_fingerprint"]
            != reconstruction["reconstruction_fingerprint"]
        ):
            errors.append(
                "source_bounded_reconstruction_fingerprint_mismatch"
            )
        if item["coverage_policy"] != expected_policy:
            errors.append(
                "source_bounded_coverage_policy_mismatch"
            )
        if (
            item["source_horizon"]
            != projection["source_horizon"]
        ):
            errors.append(
                "source_bounded_horizon_mismatch"
            )
        if (
            item["coverage_summary"]
            != projection["coverage_summary"]
        ):
            errors.append(
                "source_bounded_coverage_summary_mismatch"
            )
        if (
            item["known_coverage_keys"]
            != projection["known_coverage_keys"]
        ):
            errors.append(
                "source_bounded_known_keys_mismatch"
            )
        if (
            item["bounded_coverage_keys"]
            != projection["bounded_coverage_keys"]
        ):
            errors.append(
                "source_bounded_bounded_keys_mismatch"
            )
        if (
            item["events_without_coverage"]
            != projection["events_without_coverage"]
        ):
            errors.append(
                "source_bounded_uncovered_events_mismatch"
            )
        if item["event_count"] != projection["event_count"]:
            errors.append(
                "source_bounded_event_count_mismatch"
            )
        if (
            item["coverage_declared_event_count"]
            != projection["coverage_declared_event_count"]
        ):
            errors.append(
                "source_bounded_coverage_event_count_mismatch"
            )
        if item["status"] != projection["status"]:
            errors.append(
                "source_bounded_status_mismatch"
            )

        expected_fingerprint = (
            self._source_bounded_history_fingerprint(
                relation_id=item["relation_id"],
                reconstruction_id=item["reconstruction_id"],
                historical_cutoff=item["historical_cutoff"],
                reconstruction_fingerprint=
                    item["reconstruction_fingerprint"],
                coverage_policy=expected_policy,
                projection=projection,
            )
        )
        if (
            item["assessment_fingerprint"]
            != expected_fingerprint
        ):
            errors.append(
                "source_bounded_assessment_fingerprint_mismatch"
            )

        metadata = item.get("metadata") or {}
        required_false = (
            "missing_coverage_counted_as_negative_evidence",
            "undeclared_coverage_inferred_present",
            "undeclared_coverage_inferred_absent",
            "global_completeness_asserted",
            "source_bounded_available_status_means_complete",
            "historical_wall_recomputed",
            "sampling_bias_assessed",
            "historical_live_lane_isolation_assessed",
            "late_source_addendum_performed",
            "creates_evidence",
            "source_evidence_mutated",
            "historical_lane_mutated",
            "live_lane_mutated",
            "calibration_promoted",
            "hidden_state_inferred",
            "formal_selection_inferred",
            "consent_inferred",
        )
        required_true = (
            "source_reconstruction_verified",
            "available_source_only",
            "source_horizon_preserved",
            "coverage_declarations_preserved",
            "missing_coverage_preserved_as_unknown",
            "historian_output_cannot_upgrade_source_authority",
        )
        if (
            metadata.get("source_cluster") != "C05"
            or metadata.get("source_capability") != "CAP-088"
            or metadata.get("source_contract_class")
            != "IMPLICIT-CONTRACT"
            or metadata.get("trigger")
            != "incomplete historical source"
            or metadata.get("source_input")
            != "available source + coverage"
            or any(
                metadata.get(key) is not False
                for key in required_false
            )
            or any(
                metadata.get(key) is not True
                for key in required_true
            )
            or metadata.get("sampling_bias_owner")
            != "transaction 87"
            or metadata.get(
                "historical_live_lane_isolation_owner"
            ) != "transaction 85"
            or metadata.get("late_source_addendum_owner")
            != "transaction 86"
        ):
            errors.append(
                "source_bounded_authority_boundary_mismatch"
            )

        return {
            "ok": not errors,
            "schema": SOURCE_BOUNDED_HISTORY_SCHEMA,
            "owner": "Historian/HistoricalDecoder",
            "assessment_id": assessment_id,
            "relation_id": item["relation_id"],
            "reconstruction_id": item["reconstruction_id"],
            "historical_cutoff": item["historical_cutoff"],
            "status": item["status"],
            "errors": errors,
            "authority": {
                "available_source_only": True,
                "missing_coverage_preserved_as_unknown": True,
                "missing_coverage_counted_as_negative_evidence":
                    False,
                "global_completeness_asserted": False,
                "sampling_bias_assessed": False,
                "creates_evidence": False,
                "historical_lane_mutated": False,
                "live_lane_mutated": False,
                "hidden_state_inferred": False,
                "consent_inferred": False,
                "formal_selection_inferred": False,
            },
        }

    @staticmethod
    def _historical_live_lane_item(
        row: Any,
    ) -> dict[str, Any]:
        item = dict(row)
        for source, target in (
            ("historical_event_ids_json", "historical_event_ids"),
            ("live_event_ids_json", "live_event_ids"),
            (
                "historical_temporal_sample_ids_json",
                "historical_temporal_sample_ids",
            ),
            (
                "live_temporal_sample_ids_json",
                "live_temporal_sample_ids",
            ),
            ("historical_snapshot_ids_json", "historical_snapshot_ids"),
            ("live_snapshot_ids_json", "live_snapshot_ids"),
            ("cross_lane_references_json", "cross_lane_references"),
            ("excluded_event_ids_json", "excluded_event_ids"),
        ):
            item[target] = _decode(item.pop(source), [])
        item["metadata"] = _decode(
            item.pop("metadata_json"),
            {},
        )
        item["schema"] = HISTORICAL_LIVE_LANE_SCHEMA
        item["owner"] = "Historian/LaneManager"
        return item

    def _historical_live_lane_projection(
        self,
        *,
        relation_id: str,
        observed_at: str,
    ) -> dict[str, Any]:
        observed = self._historical_reconstruction_timestamp(
            observed_at
        )
        observed_at = observed.isoformat()
        with self.store.connect() as c:
            event_rows = c.execute(
                """
                SELECT * FROM evidence_events
                WHERE relation_id=?
                ORDER BY ingest_sequence,event_id
                """,
                (relation_id,),
            ).fetchall()
            temporal_rows = c.execute(
                """
                SELECT * FROM relational_temporal_samples
                WHERE relation_id=?
                ORDER BY created_at,sample_id
                """,
                (relation_id,),
            ).fetchall()
            snapshot_rows = c.execute(
                """
                SELECT * FROM snapshots
                WHERE relation_id=?
                ORDER BY created_at,snapshot_id
                """,
                (relation_id,),
            ).fetchall()
            calibration_rows = c.execute(
                """
                SELECT calibration_id,event_id,created_at
                FROM calibration_decisions
                WHERE relation_id=?
                ORDER BY created_at,calibration_id
                """,
                (relation_id,),
            ).fetchall()
            gate_rows = c.execute(
                """
                SELECT gate_id,source_event_id,created_at
                FROM gates
                WHERE relation_id=?
                ORDER BY created_at,gate_id
                """,
                (relation_id,),
            ).fetchall()
            decision_rows = c.execute(
                """
                SELECT decision_id,event_id,engine,created_at
                FROM derived_decisions
                WHERE relation_id=?
                ORDER BY created_at,decision_id
                """,
                (relation_id,),
            ).fetchall()
            forecast_rows = c.execute(
                """
                SELECT forecast_id,basis_event_ids_json,created_at
                FROM forecasts
                WHERE relation_id=?
                ORDER BY created_at,forecast_id
                """,
                (relation_id,),
            ).fetchall()

        def at_or_before(value: Any) -> bool:
            try:
                return (
                    self._historical_reconstruction_timestamp(value)
                    <= observed
                )
            except ValueError:
                return False

        historical_event_ids: list[str] = []
        live_event_ids: list[str] = []
        excluded_event_ids: list[str] = []
        historian_marked_runtime_eligible: list[str] = []
        for row in event_rows:
            if not at_or_before(row["ingested_at"]):
                continue
            event_id = str(row["event_id"])
            coverage = _decode(row["coverage_json"], {})
            historian_eligible = (
                isinstance(coverage, dict)
                and coverage.get("historian_eligible") is True
            )
            runtime_eligible = bool(row["runtime_eligible"])
            if historian_eligible:
                historical_event_ids.append(event_id)
                if runtime_eligible:
                    historian_marked_runtime_eligible.append(
                        event_id
                    )
            elif runtime_eligible:
                live_event_ids.append(event_id)
            else:
                excluded_event_ids.append(event_id)

        historical_event_ids = sorted(historical_event_ids)
        live_event_ids = sorted(live_event_ids)
        excluded_event_ids = sorted(excluded_event_ids)
        historical_set = set(historical_event_ids)
        live_set = set(live_event_ids)

        historical_temporal_sample_ids: list[str] = []
        live_temporal_sample_ids: list[str] = []
        cross_lane_references: list[dict[str, Any]] = []

        for row in temporal_rows:
            if not at_or_before(row["created_at"]):
                continue
            event_id = str(row["event_id"] or "")
            sample_id = str(row["sample_id"])
            if event_id in historical_set:
                historical_temporal_sample_ids.append(sample_id)
                if bool(row["eligible"]):
                    cross_lane_references.append(
                        {
                            "surface": "temporal_learning",
                            "reference_id": sample_id,
                            "event_id": event_id,
                            "reason":
                                "historical_event_has_eligible_temporal_sample",
                        }
                    )
            elif event_id in live_set:
                live_temporal_sample_ids.append(sample_id)

        historical_snapshot_ids: list[str] = []
        live_snapshot_ids: list[str] = []
        for row in snapshot_rows:
            if not at_or_before(row["created_at"]):
                continue
            snapshot_id = str(row["snapshot_id"])
            kind = str(row["snapshot_kind"])
            event_id = str(row["event_id"] or "")
            if kind == "migration":
                historical_snapshot_ids.append(snapshot_id)
                if event_id in live_set:
                    cross_lane_references.append(
                        {
                            "surface": "historical_snapshot",
                            "reference_id": snapshot_id,
                            "event_id": event_id,
                            "reason":
                                "live_event_referenced_by_historical_snapshot",
                        }
                    )
            else:
                live_snapshot_ids.append(snapshot_id)
                if event_id in historical_set:
                    cross_lane_references.append(
                        {
                            "surface": "live_snapshot",
                            "reference_id": snapshot_id,
                            "event_id": event_id,
                            "reason":
                                "historical_event_referenced_by_live_snapshot",
                        }
                    )

        for event_id in historian_marked_runtime_eligible:
            cross_lane_references.append(
                {
                    "surface": "evidence_namespace",
                    "reference_id": event_id,
                    "event_id": event_id,
                    "reason":
                        "historian_eligible_event_is_runtime_eligible",
                }
            )

        overlap = sorted(historical_set & live_set)
        for event_id in overlap:
            cross_lane_references.append(
                {
                    "surface": "evidence_namespace",
                    "reference_id": event_id,
                    "event_id": event_id,
                    "reason":
                        "event_classified_in_both_historical_and_live_namespaces",
                }
            )

        for row in calibration_rows:
            if not at_or_before(row["created_at"]):
                continue
            event_id = str(row["event_id"] or "")
            if event_id in historical_set:
                cross_lane_references.append(
                    {
                        "surface": "calibration",
                        "reference_id": str(row["calibration_id"]),
                        "event_id": event_id,
                        "reason":
                            "historical_event_referenced_by_calibration",
                    }
                )

        for row in gate_rows:
            if not at_or_before(row["created_at"]):
                continue
            event_id = str(row["source_event_id"] or "")
            if event_id in historical_set:
                cross_lane_references.append(
                    {
                        "surface": "boundary_gate",
                        "reference_id": str(row["gate_id"]),
                        "event_id": event_id,
                        "reason":
                            "historical_event_referenced_by_gate",
                    }
                )

        for row in decision_rows:
            if not at_or_before(row["created_at"]):
                continue
            event_id = str(row["event_id"] or "")
            engine = str(row["engine"] or "").strip().lower()
            if event_id in historical_set and engine != "historian":
                cross_lane_references.append(
                    {
                        "surface": "derived_decision",
                        "reference_id": str(row["decision_id"]),
                        "event_id": event_id,
                        "reason":
                            "historical_event_referenced_by_non_historian_decision",
                        "engine": engine,
                    }
                )

        for row in forecast_rows:
            if not at_or_before(row["created_at"]):
                continue
            basis_ids = _decode(
                row["basis_event_ids_json"],
                [],
            )
            for event_id in sorted(
                historical_set & {
                    str(value)
                    for value in basis_ids
                }
            ):
                cross_lane_references.append(
                    {
                        "surface": "forecast",
                        "reference_id": str(row["forecast_id"]),
                        "event_id": event_id,
                        "reason":
                            "historical_event_used_as_live_forecast_basis",
                    }
                )

        historical_temporal_sample_ids.sort()
        live_temporal_sample_ids.sort()
        historical_snapshot_ids.sort()
        live_snapshot_ids.sort()
        cross_lane_references.sort(
            key=lambda item: (
                str(item.get("surface") or ""),
                str(item.get("reference_id") or ""),
                str(item.get("event_id") or ""),
                str(item.get("reason") or ""),
            )
        )

        if not historical_event_ids:
            status = "NO_HISTORICAL_NAMESPACE_EVENTS"
        elif cross_lane_references:
            status = "HISTORICAL_LIVE_LANE_ISOLATION_VIOLATION"
        else:
            status = "HISTORICAL_LIVE_LANES_ISOLATED"

        return {
            "observed_at": observed_at,
            "historical_event_ids": historical_event_ids,
            "live_event_ids": live_event_ids,
            "historical_temporal_sample_ids":
                historical_temporal_sample_ids,
            "live_temporal_sample_ids":
                live_temporal_sample_ids,
            "historical_snapshot_ids":
                historical_snapshot_ids,
            "live_snapshot_ids": live_snapshot_ids,
            "cross_lane_references": cross_lane_references,
            "excluded_event_ids": excluded_event_ids,
            "historical_event_count": len(historical_event_ids),
            "live_event_count": len(live_event_ids),
            "cross_lane_reference_count":
                len(cross_lane_references),
            "status": status,
        }

    @staticmethod
    def _historical_live_lane_manifest(
        projection: dict[str, Any],
    ) -> str:
        payload = {
            key: value
            for key, value in projection.items()
            if key != "observed_at"
        }
        return hashlib.sha256(
            _json(payload).encode("utf-8")
        ).hexdigest()

    @staticmethod
    def _historical_live_lane_fingerprint(
        *,
        relation_id: str,
        namespace_manifest_sha256: str,
        projection: dict[str, Any],
    ) -> str:
        return hashlib.sha256(
            _json(
                {
                    "relation_id": relation_id,
                    "namespace_manifest_sha256":
                        namespace_manifest_sha256,
                    "status": projection["status"],
                    "cross_lane_references":
                        projection["cross_lane_references"],
                }
            ).encode("utf-8")
        ).hexdigest()

    def assess_historical_live_lane_isolation(
        self,
        *,
        relation_id: str,
        note: str = "",
        actor: str = "system",
    ) -> dict[str, Any]:
        relation_id = str(relation_id or "").strip()
        if not relation_id:
            raise ValueError(
                HISTORICAL_LIVE_LANE_ERROR
                + ": relation_id is required"
            )
        self.store.get_relation(relation_id)
        observed_at = now()
        projection = self._historical_live_lane_projection(
            relation_id=relation_id,
            observed_at=observed_at,
        )
        namespace_manifest_sha256 = (
            self._historical_live_lane_manifest(projection)
        )
        isolation_fingerprint = (
            self._historical_live_lane_fingerprint(
                relation_id=relation_id,
                namespace_manifest_sha256=
                    namespace_manifest_sha256,
                projection=projection,
            )
        )

        with self.store.connect() as c:
            existing_rows = c.execute(
                """
                SELECT *
                FROM relational_historical_live_lane_receipts
                WHERE relation_id=?
                  AND namespace_manifest_sha256=?
                ORDER BY created_at ASC
                """,
                (
                    relation_id,
                    namespace_manifest_sha256,
                ),
            ).fetchall()
        for row in existing_rows:
            item = self._historical_live_lane_item(row)
            verification = (
                self.verify_historical_live_lane_isolation(
                    item["receipt_id"]
                )
            )
            if not verification["ok"]:
                raise RuntimeError(
                    HISTORICAL_LIVE_LANE_ERROR
                    + ": existing lane-isolation receipt "
                    "readback verification failed"
                )
            if (
                item["isolation_fingerprint"]
                == isolation_fingerprint
            ):
                item["verification"] = verification
                item["deduplicated"] = True
                return item

        receipt_id = (
            "rel-historical-live-lanes-"
            + uuid.uuid4().hex
        )
        metadata = {
            "source_cluster": "C05/C06",
            "source_capability": "CAP-089",
            "source_contract_class": "EXPLICIT",
            "trigger": "historical ingest",
            "source_input":
                "historical namespace + live namespace",
            "historical_namespace_rule":
                "coverage.historian_eligible=true",
            "historical_runtime_eligible_required": False,
            "live_namespace_rule":
                "runtime_eligible=true and not historian-marked",
            "historical_snapshot_kind": "migration",
            "historical_events_remain_historian_queryable": True,
            "historical_events_enter_live_runtime": False,
            "historical_temporal_samples_enter_live_learning":
                False,
            "historical_events_mutate_live_snapshots": False,
            "historical_events_mutate_calibration": False,
            "historical_events_mutate_gates": False,
            "historical_events_feed_live_forecasts": False,
            "historian_decisions_may_reference_historical_events":
                True,
            "non_historian_decisions_may_reference_historical_events":
                False,
            "historical_live_comparison_is_read_only": True,
            "calendar_lock_comparison_owner":
                "transactions 77-80",
            "late_source_addendum_performed": False,
            "late_source_addendum_owner": "transaction 86",
            "sampling_bias_assessed": False,
            "sampling_bias_owner": "transaction 87",
            "creates_evidence": False,
            "source_evidence_mutated": False,
            "historical_lane_mutated": False,
            "live_lane_mutated": False,
            "calibration_promoted": False,
            "hidden_state_inferred": False,
            "formal_selection_inferred": False,
            "consent_inferred": False,
        }

        with self.store.connect() as c:
            c.execute(
                """
                INSERT INTO relational_historical_live_lane_receipts(
                    receipt_id,relation_id,observed_at,
                    namespace_manifest_sha256,
                    historical_event_ids_json,live_event_ids_json,
                    historical_temporal_sample_ids_json,
                    live_temporal_sample_ids_json,
                    historical_snapshot_ids_json,
                    live_snapshot_ids_json,
                    cross_lane_references_json,
                    excluded_event_ids_json,
                    historical_event_count,live_event_count,
                    cross_lane_reference_count,status,
                    isolation_fingerprint,note,metadata_json,
                    created_at
                ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                """,
                (
                    receipt_id,
                    relation_id,
                    projection["observed_at"],
                    namespace_manifest_sha256,
                    _json(projection["historical_event_ids"]),
                    _json(projection["live_event_ids"]),
                    _json(
                        projection[
                            "historical_temporal_sample_ids"
                        ]
                    ),
                    _json(
                        projection[
                            "live_temporal_sample_ids"
                        ]
                    ),
                    _json(
                        projection["historical_snapshot_ids"]
                    ),
                    _json(projection["live_snapshot_ids"]),
                    _json(projection["cross_lane_references"]),
                    _json(projection["excluded_event_ids"]),
                    projection["historical_event_count"],
                    projection["live_event_count"],
                    projection["cross_lane_reference_count"],
                    projection["status"],
                    isolation_fingerprint,
                    str(note or "").strip()[:8000],
                    _json(metadata),
                    projection["observed_at"],
                ),
            )
            self.store._audit(
                c,
                relation_id,
                "HISTORIAN_LANE_ISOLATION_ASSESSED",
                "historian_lane_isolation",
                receipt_id,
                actor=actor,
                payload={
                    "historical_event_count":
                        projection["historical_event_count"],
                    "live_event_count":
                        projection["live_event_count"],
                    "cross_lane_reference_count":
                        projection[
                            "cross_lane_reference_count"
                        ],
                    "status": projection["status"],
                },
            )
            row = c.execute(
                """
                SELECT *
                FROM relational_historical_live_lane_receipts
                WHERE receipt_id=?
                """,
                (receipt_id,),
            ).fetchone()

        item = self._historical_live_lane_item(row)
        verification = (
            self.verify_historical_live_lane_isolation(
                receipt_id
            )
        )
        if not verification["ok"]:
            raise RuntimeError(
                HISTORICAL_LIVE_LANE_ERROR
                + ": lane-isolation readback "
                "verification failed"
            )
        item["verification"] = verification
        item["deduplicated"] = False
        return item

    def list_historical_live_lane_receipts(
        self,
        relation_id: str,
        *,
        limit: int = 200,
    ) -> list[dict[str, Any]]:
        self.store.get_relation(relation_id)
        with self.store.connect() as c:
            rows = c.execute(
                """
                SELECT *
                FROM relational_historical_live_lane_receipts
                WHERE relation_id=?
                ORDER BY observed_at DESC,created_at DESC
                LIMIT ?
                """,
                (
                    str(relation_id).strip(),
                    max(1, min(1000, int(limit))),
                ),
            ).fetchall()
        return [
            self._historical_live_lane_item(row)
            for row in rows
        ]

    def verify_historical_live_lane_isolation(
        self,
        receipt_id: str,
    ) -> dict[str, Any]:
        receipt_id = str(receipt_id or "").strip()
        with self.store.connect() as c:
            row = c.execute(
                """
                SELECT *
                FROM relational_historical_live_lane_receipts
                WHERE receipt_id=?
                """,
                (receipt_id,),
            ).fetchone()
        if row is None:
            return {
                "ok": False,
                "schema": HISTORICAL_LIVE_LANE_SCHEMA,
                "errors": ["missing_historical_live_lane_receipt"],
            }
        item = self._historical_live_lane_item(row)
        errors: list[str] = []
        try:
            projection = self._historical_live_lane_projection(
                relation_id=item["relation_id"],
                observed_at=item["observed_at"],
            )
        except ValueError:
            return {
                "ok": False,
                "schema": HISTORICAL_LIVE_LANE_SCHEMA,
                "receipt_id": receipt_id,
                "errors": ["lane_projection_failed"],
            }

        fields = (
            "historical_event_ids",
            "live_event_ids",
            "historical_temporal_sample_ids",
            "live_temporal_sample_ids",
            "historical_snapshot_ids",
            "live_snapshot_ids",
            "cross_lane_references",
            "excluded_event_ids",
            "historical_event_count",
            "live_event_count",
            "cross_lane_reference_count",
            "status",
        )
        for field in fields:
            if item[field] != projection[field]:
                errors.append(
                    "historical_live_lane_"
                    + field
                    + "_mismatch"
                )

        expected_manifest = (
            self._historical_live_lane_manifest(projection)
        )
        if (
            item["namespace_manifest_sha256"]
            != expected_manifest
        ):
            errors.append(
                "historical_live_lane_manifest_mismatch"
            )
        expected_fingerprint = (
            self._historical_live_lane_fingerprint(
                relation_id=item["relation_id"],
                namespace_manifest_sha256=
                    expected_manifest,
                projection=projection,
            )
        )
        if (
            item["isolation_fingerprint"]
            != expected_fingerprint
        ):
            errors.append(
                "historical_live_lane_fingerprint_mismatch"
            )

        metadata = item.get("metadata") or {}
        required_false = (
            "historical_runtime_eligible_required",
            "historical_events_enter_live_runtime",
            "historical_temporal_samples_enter_live_learning",
            "historical_events_mutate_live_snapshots",
            "historical_events_mutate_calibration",
            "historical_events_mutate_gates",
            "historical_events_feed_live_forecasts",
            "non_historian_decisions_may_reference_historical_events",
            "late_source_addendum_performed",
            "sampling_bias_assessed",
            "creates_evidence",
            "source_evidence_mutated",
            "historical_lane_mutated",
            "live_lane_mutated",
            "calibration_promoted",
            "hidden_state_inferred",
            "formal_selection_inferred",
            "consent_inferred",
        )
        required_true = (
            "historical_events_remain_historian_queryable",
            "historian_decisions_may_reference_historical_events",
            "historical_live_comparison_is_read_only",
        )
        if (
            metadata.get("source_cluster") != "C05/C06"
            or metadata.get("source_capability") != "CAP-089"
            or metadata.get("source_contract_class") != "EXPLICIT"
            or metadata.get("trigger") != "historical ingest"
            or metadata.get("source_input")
            != "historical namespace + live namespace"
            or metadata.get("historical_namespace_rule")
            != "coverage.historian_eligible=true"
            or metadata.get("live_namespace_rule")
            != "runtime_eligible=true and not historian-marked"
            or any(
                metadata.get(key) is not False
                for key in required_false
            )
            or any(
                metadata.get(key) is not True
                for key in required_true
            )
            or metadata.get("late_source_addendum_owner")
            != "transaction 86"
            or metadata.get("sampling_bias_owner")
            != "transaction 87"
        ):
            errors.append(
                "historical_live_lane_authority_boundary_mismatch"
            )

        return {
            "ok": not errors,
            "schema": HISTORICAL_LIVE_LANE_SCHEMA,
            "owner": "Historian/LaneManager",
            "receipt_id": receipt_id,
            "relation_id": item["relation_id"],
            "observed_at": item["observed_at"],
            "status": item["status"],
            "errors": errors,
            "authority": {
                "historical_events_enter_live_runtime": False,
                "historical_temporal_samples_enter_live_learning":
                    False,
                "historical_events_mutate_live_snapshots": False,
                "historical_events_mutate_calibration": False,
                "historical_events_mutate_gates": False,
                "historical_events_feed_live_forecasts": False,
                "historical_live_comparison_is_read_only": True,
                "creates_evidence": False,
                "historical_lane_mutated": False,
                "live_lane_mutated": False,
                "hidden_state_inferred": False,
                "consent_inferred": False,
                "formal_selection_inferred": False,
            },
        }

    @staticmethod
    def _late_history_reconstruction_item(
        row: Any,
    ) -> dict[str, Any]:
        item = dict(row)
        for source, target in (
            ("baseline_event_ids_json", "baseline_event_ids"),
            ("late_event_ids_json", "late_event_ids"),
            ("ordered_event_ids_json", "ordered_event_ids"),
            ("ordered_events_json", "ordered_events"),
            ("insertion_points_json", "insertion_points"),
        ):
            item[target] = _decode(item.pop(source), [])
        item["metadata"] = _decode(
            item.pop("metadata_json"),
            {},
        )
        item["schema"] = LATE_HISTORY_RECONSTRUCTION_SCHEMA
        item["owner"] = "Historian/LateHistoryHandler"
        return item

    @staticmethod
    def _late_history_event_projection(
        row: Any,
        *,
        knowledge_role: str,
    ) -> dict[str, Any]:
        return {
            "event_id": str(row["event_id"]),
            "event_time": str(row["event_time"]),
            "available_to_engine_at":
                str(row["available_to_engine_at"]),
            "ingested_at": str(row["ingested_at"]),
            "ingest_sequence": int(row["ingest_sequence"]),
            "knowledge_role": knowledge_role,
            "source_kind": str(row["source_kind"]),
            "source_ref": str(row["source_ref"]),
            "source_revision_id":
                str(row["source_revision_id"]),
            "evidence_unit_id": str(row["evidence_unit_id"]),
            "episode_id": (
                str(row["episode_id"])
                if row["episode_id"]
                else None
            ),
            "event_origin": str(row["event_origin"]),
            "source_tier": str(row["source_tier"]),
            "runtime_eligible": bool(row["runtime_eligible"]),
            "modality": str(row["modality"]),
            "channel": (
                str(row["channel"])
                if row["channel"]
                else None
            ),
            "coverage": _decode(row["coverage_json"], {}),
            "source_cursor": _decode(
                row["source_cursor_json"],
                {},
            ),
            "metadata": _decode(row["metadata_json"], {}),
        }

    def _late_history_reconstruction_projection(
        self,
        *,
        relation_id: str,
        addendum: dict[str, Any],
    ) -> dict[str, Any]:
        close_date = str(addendum["close_date"])
        frozen_horizon = int(
            addendum["frozen_source_horizon_sequence"]
        )
        late_ids = [
            str(value)
            for value in addendum["evidence_event_ids"]
        ]
        late_set = set(late_ids)
        with self.store.connect() as c:
            rows = c.execute(
                """
                SELECT * FROM evidence_events
                WHERE relation_id=?
                ORDER BY event_time,ingest_sequence,event_id
                """,
                (relation_id,),
            ).fetchall()

        baseline_rows: list[Any] = []
        late_rows: list[Any] = []
        for row in rows:
            event_id = str(row["event_id"])
            event_date = str(row["event_time"])[:10]
            sequence = int(row["ingest_sequence"])
            if (
                sequence <= frozen_horizon
                and event_date <= close_date
            ):
                baseline_rows.append(row)
            elif event_id in late_set:
                late_rows.append(row)

        found_late_ids = {
            str(row["event_id"])
            for row in late_rows
        }
        missing_late_ids = sorted(late_set - found_late_ids)
        if missing_late_ids:
            raise RuntimeError(
                LATE_HISTORY_RECONSTRUCTION_ERROR
                + ": addendum evidence missing from immutable source ledger"
            )

        projected: list[dict[str, Any]] = []
        for row in baseline_rows:
            projected.append(
                self._late_history_event_projection(
                    row,
                    knowledge_role="KNOWN_AT_FROZEN_HORIZON",
                )
            )
        for row in late_rows:
            projected.append(
                self._late_history_event_projection(
                    row,
                    knowledge_role="LATE_RECOVERED_AFTER_FREEZE",
                )
            )

        projected.sort(
            key=lambda item: (
                self._historical_reconstruction_timestamp(
                    item["event_time"]
                ),
                int(item["ingest_sequence"]),
                str(item["event_id"]),
            )
        )
        baseline_event_ids = [
            str(row["event_id"])
            for row in baseline_rows
        ]
        baseline_event_ids.sort()
        ordered_event_ids = [
            str(item["event_id"])
            for item in projected
        ]
        insertion_points = [
            {
                "event_id": event_id,
                "event_time": next(
                    item["event_time"]
                    for item in projected
                    if item["event_id"] == event_id
                ),
                "ordered_index": ordered_event_ids.index(event_id),
                "recovered_after_frozen_horizon": True,
            }
            for event_id in late_ids
        ]

        status = (
            "HISTORICAL_ADDENDUM_RECONSTRUCTED"
            if baseline_rows
            else "HISTORICAL_ADDENDUM_RECONSTRUCTED_WITH_EMPTY_BASELINE"
        )
        return {
            "baseline_event_ids": baseline_event_ids,
            "late_event_ids": late_ids,
            "ordered_event_ids": ordered_event_ids,
            "ordered_events": projected,
            "insertion_points": insertion_points,
            "baseline_event_count": len(baseline_event_ids),
            "late_event_count": len(late_ids),
            "event_count": len(projected),
            "status": status,
        }

    @staticmethod
    def _late_history_source_manifest_sha256(
        *,
        relation_id: str,
        close_date: str,
        addendum_id: str,
        addendum_sha256: str,
        formal_freeze_sha256: str,
        frozen_source_horizon_sequence: int,
        projection: dict[str, Any],
    ) -> str:
        payload = {
            "relation_id": relation_id,
            "close_date": close_date,
            "addendum_id": addendum_id,
            "addendum_sha256": addendum_sha256,
            "formal_freeze_sha256": formal_freeze_sha256,
            "frozen_source_horizon_sequence":
                int(frozen_source_horizon_sequence),
            "projection": projection,
        }
        return hashlib.sha256(
            _json(payload).encode("utf-8")
        ).hexdigest()

    @staticmethod
    def _late_history_reconstruction_fingerprint(
        *,
        relation_id: str,
        close_date: str,
        addendum_id: str,
        addendum_version: int,
        addendum_sha256: str,
        source_manifest_sha256: str,
        status: str,
    ) -> str:
        return hashlib.sha256(
            _json(
                {
                    "relation_id": relation_id,
                    "close_date": close_date,
                    "addendum_id": addendum_id,
                    "addendum_version": int(addendum_version),
                    "addendum_sha256": addendum_sha256,
                    "source_manifest_sha256":
                        source_manifest_sha256,
                    "status": status,
                }
            ).encode("utf-8")
        ).hexdigest()

    def reconstruct_late_historical_addendum(
        self,
        *,
        relation_id: str,
        addendum_id: str,
        note: str = "",
        actor: str = "system",
    ) -> dict[str, Any]:
        relation_id = str(relation_id or "").strip()
        addendum_id = str(addendum_id or "").strip()
        if not relation_id or not addendum_id:
            raise ValueError(
                LATE_HISTORY_RECONSTRUCTION_ERROR
                + ": relation_id and addendum_id are required"
            )
        self.store.get_relation(relation_id)
        with self.store.connect() as c:
            row = c.execute(
                """
                SELECT *
                FROM relational_late_evidence_addenda
                WHERE addendum_id=? AND relation_id=?
                """,
                (addendum_id, relation_id),
            ).fetchone()
        if row is None:
            raise KeyError(addendum_id)
        addendum = self._late_addendum_item(row)
        addendum_verification = self.verify_late_evidence_addendum(
            addendum_id
        )
        if not addendum_verification["ok"]:
            raise RuntimeError(
                LATE_HISTORY_RECONSTRUCTION_ERROR
                + ": late-evidence addendum verification failed"
            )

        projection = self._late_history_reconstruction_projection(
            relation_id=relation_id,
            addendum=addendum,
        )
        source_manifest_sha256 = (
            self._late_history_source_manifest_sha256(
                relation_id=relation_id,
                close_date=addendum["close_date"],
                addendum_id=addendum_id,
                addendum_sha256=addendum["addendum_sha256"],
                formal_freeze_sha256=
                    addendum["formal_freeze_sha256"],
                frozen_source_horizon_sequence=
                    addendum[
                        "frozen_source_horizon_sequence"
                    ],
                projection=projection,
            )
        )
        reconstruction_fingerprint = (
            self._late_history_reconstruction_fingerprint(
                relation_id=relation_id,
                close_date=addendum["close_date"],
                addendum_id=addendum_id,
                addendum_version=int(addendum["version"]),
                addendum_sha256=addendum["addendum_sha256"],
                source_manifest_sha256=
                    source_manifest_sha256,
                status=projection["status"],
            )
        )

        with self.store.connect() as c:
            existing_rows = c.execute(
                """
                SELECT *
                FROM relational_late_history_reconstructions
                WHERE relation_id=?
                  AND addendum_id=?
                  AND addendum_sha256=?
                  AND source_manifest_sha256=?
                ORDER BY created_at ASC
                """,
                (
                    relation_id,
                    addendum_id,
                    addendum["addendum_sha256"],
                    source_manifest_sha256,
                ),
            ).fetchall()
        for existing in existing_rows:
            item = self._late_history_reconstruction_item(
                existing
            )
            verification = (
                self.verify_late_historical_reconstruction(
                    item["reconstruction_id"]
                )
            )
            if not verification["ok"]:
                raise RuntimeError(
                    LATE_HISTORY_RECONSTRUCTION_ERROR
                    + ": existing reconstruction readback "
                    "verification failed"
                )
            if (
                item["reconstruction_fingerprint"]
                == reconstruction_fingerprint
            ):
                item["verification"] = verification
                item["deduplicated"] = True
                return item

        reconstruction_id = (
            "rel-late-history-reconstruction-"
            + uuid.uuid4().hex
        )
        metadata = {
            "source_cluster": "C05",
            "source_capability": "CAP-090",
            "source_contract_class": "EXPLICIT",
            "trigger": "late historical source",
            "source_input": "prior history + EventTime",
            "foundation_addendum_schema":
                LATE_EVIDENCE_ADDENDUM_SCHEMA,
            "foundation_addendum_verified": True,
            "late_source_inserted_by_event_time": True,
            "frozen_knowledge_boundary_preserved": True,
            "prior_history_rewritten": False,
            "formal_close_rewritten": False,
            "formal_snapshot_rewritten": False,
            "formal_freeze_rewritten": False,
            "frozen_source_horizon_rewritten": False,
            "prior_forecast_knowledge_time_preserved": True,
            "forecast_claims_rewritten": False,
            "forecast_outcomes_consulted": False,
            "available_to_engine_at_preserved": True,
            "ingested_at_preserved": True,
            "event_origin_preserved": True,
            "runtime_eligibility_preserved": True,
            "source_evidence_mutated": False,
            "historical_reconstruction_performed": True,
            "reanalysis_performed": False,
            "replay_reinference_distinction_assessed": False,
            "replay_reinference_owner": "transaction 89",
            "live_snapshots_consulted": False,
            "live_lane_mutated": False,
            "calibration_promoted": False,
            "hidden_state_inferred": False,
            "formal_selection_inferred": False,
            "consent_inferred": False,
        }

        with self.store.connect() as c:
            c.execute(
                """
                INSERT INTO relational_late_history_reconstructions(
                    reconstruction_id,relation_id,close_date,
                    addendum_id,addendum_version,addendum_sha256,
                    formal_freeze_id,formal_freeze_sha256,
                    frozen_source_horizon_sequence,
                    source_manifest_sha256,
                    baseline_event_ids_json,late_event_ids_json,
                    ordered_event_ids_json,ordered_events_json,
                    insertion_points_json,baseline_event_count,
                    late_event_count,event_count,status,
                    reconstruction_fingerprint,note,metadata_json,
                    created_at
                ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                """,
                (
                    reconstruction_id,
                    relation_id,
                    addendum["close_date"],
                    addendum_id,
                    int(addendum["version"]),
                    addendum["addendum_sha256"],
                    addendum["formal_freeze_id"],
                    addendum["formal_freeze_sha256"],
                    int(
                        addendum[
                            "frozen_source_horizon_sequence"
                        ]
                    ),
                    source_manifest_sha256,
                    _json(projection["baseline_event_ids"]),
                    _json(projection["late_event_ids"]),
                    _json(projection["ordered_event_ids"]),
                    _json(projection["ordered_events"]),
                    _json(projection["insertion_points"]),
                    projection["baseline_event_count"],
                    projection["late_event_count"],
                    projection["event_count"],
                    projection["status"],
                    reconstruction_fingerprint,
                    str(note or "").strip()[:8000],
                    _json(metadata),
                    now(),
                ),
            )
            self.store._audit(
                c,
                relation_id,
                "HISTORIAN_LATE_HISTORY_RECONSTRUCTED",
                "historian_late_history_reconstruction",
                reconstruction_id,
                actor=actor,
                payload={
                    "close_date": addendum["close_date"],
                    "addendum_id": addendum_id,
                    "addendum_version": int(
                        addendum["version"]
                    ),
                    "late_event_ids":
                        projection["late_event_ids"],
                    "insertion_points":
                        projection["insertion_points"],
                    "formal_history_rewritten": False,
                    "prior_forecast_knowledge_time_preserved":
                        True,
                },
            )
            stored = c.execute(
                """
                SELECT *
                FROM relational_late_history_reconstructions
                WHERE reconstruction_id=?
                """,
                (reconstruction_id,),
            ).fetchone()

        item = self._late_history_reconstruction_item(stored)
        verification = (
            self.verify_late_historical_reconstruction(
                reconstruction_id
            )
        )
        if not verification["ok"]:
            raise RuntimeError(
                LATE_HISTORY_RECONSTRUCTION_ERROR
                + ": reconstruction readback verification failed"
            )
        item["verification"] = verification
        item["deduplicated"] = False
        return item

    def list_late_historical_reconstructions(
        self,
        relation_id: str,
        *,
        addendum_id: str | None = None,
        limit: int = 200,
    ) -> list[dict[str, Any]]:
        self.store.get_relation(relation_id)
        where = ["relation_id=?"]
        args: list[Any] = [str(relation_id).strip()]
        if addendum_id:
            where.append("addendum_id=?")
            args.append(str(addendum_id).strip())
        args.append(max(1, min(1000, int(limit))))
        with self.store.connect() as c:
            rows = c.execute(
                f"""
                SELECT *
                FROM relational_late_history_reconstructions
                WHERE {" AND ".join(where)}
                ORDER BY close_date DESC,addendum_version DESC,
                         created_at DESC
                LIMIT ?
                """,
                tuple(args),
            ).fetchall()
        return [
            self._late_history_reconstruction_item(row)
            for row in rows
        ]

    def verify_late_historical_reconstruction(
        self,
        reconstruction_id: str,
    ) -> dict[str, Any]:
        reconstruction_id = str(
            reconstruction_id or ""
        ).strip()
        with self.store.connect() as c:
            row = c.execute(
                """
                SELECT *
                FROM relational_late_history_reconstructions
                WHERE reconstruction_id=?
                """,
                (reconstruction_id,),
            ).fetchone()
            if row is None:
                return {
                    "ok": False,
                    "schema": LATE_HISTORY_RECONSTRUCTION_SCHEMA,
                    "errors": [
                        "missing_late_history_reconstruction"
                    ],
                }
            item = self._late_history_reconstruction_item(row)
            addendum_row = c.execute(
                """
                SELECT *
                FROM relational_late_evidence_addenda
                WHERE addendum_id=? AND relation_id=?
                """,
                (
                    item["addendum_id"],
                    item["relation_id"],
                ),
            ).fetchone()

        errors: list[str] = []
        if addendum_row is None:
            return {
                "ok": False,
                "schema": LATE_HISTORY_RECONSTRUCTION_SCHEMA,
                "reconstruction_id": reconstruction_id,
                "errors": ["late_evidence_addendum_missing"],
            }
        addendum = self._late_addendum_item(addendum_row)
        addendum_verification = self.verify_late_evidence_addendum(
            item["addendum_id"]
        )
        if not addendum_verification["ok"]:
            errors.append(
                "late_evidence_addendum_verification_failed"
            )

        projection = self._late_history_reconstruction_projection(
            relation_id=item["relation_id"],
            addendum=addendum,
        )
        if item["close_date"] != addendum["close_date"]:
            errors.append(
                "late_history_close_date_mismatch"
            )
        if item["addendum_version"] != int(addendum["version"]):
            errors.append(
                "late_history_addendum_version_mismatch"
            )
        if item["addendum_sha256"] != addendum["addendum_sha256"]:
            errors.append(
                "late_history_addendum_hash_mismatch"
            )
        if (
            item["formal_freeze_id"]
            != addendum["formal_freeze_id"]
            or item["formal_freeze_sha256"]
            != addendum["formal_freeze_sha256"]
            or item["frozen_source_horizon_sequence"]
            != int(addendum["frozen_source_horizon_sequence"])
        ):
            errors.append(
                "late_history_freeze_lineage_mismatch"
            )

        for field in (
            "baseline_event_ids",
            "late_event_ids",
            "ordered_event_ids",
            "ordered_events",
            "insertion_points",
            "baseline_event_count",
            "late_event_count",
            "event_count",
            "status",
        ):
            if item[field] != projection[field]:
                errors.append(
                    "late_history_" + field + "_mismatch"
                )

        expected_manifest = (
            self._late_history_source_manifest_sha256(
                relation_id=item["relation_id"],
                close_date=item["close_date"],
                addendum_id=item["addendum_id"],
                addendum_sha256=item["addendum_sha256"],
                formal_freeze_sha256=
                    item["formal_freeze_sha256"],
                frozen_source_horizon_sequence=
                    item["frozen_source_horizon_sequence"],
                projection=projection,
            )
        )
        if item["source_manifest_sha256"] != expected_manifest:
            errors.append(
                "late_history_source_manifest_mismatch"
            )
        expected_fingerprint = (
            self._late_history_reconstruction_fingerprint(
                relation_id=item["relation_id"],
                close_date=item["close_date"],
                addendum_id=item["addendum_id"],
                addendum_version=item["addendum_version"],
                addendum_sha256=item["addendum_sha256"],
                source_manifest_sha256=expected_manifest,
                status=projection["status"],
            )
        )
        if (
            item["reconstruction_fingerprint"]
            != expected_fingerprint
        ):
            errors.append(
                "late_history_reconstruction_fingerprint_mismatch"
            )

        metadata = item.get("metadata") or {}
        required_false = (
            "prior_history_rewritten",
            "formal_close_rewritten",
            "formal_snapshot_rewritten",
            "formal_freeze_rewritten",
            "frozen_source_horizon_rewritten",
            "forecast_claims_rewritten",
            "forecast_outcomes_consulted",
            "source_evidence_mutated",
            "reanalysis_performed",
            "replay_reinference_distinction_assessed",
            "live_snapshots_consulted",
            "live_lane_mutated",
            "calibration_promoted",
            "hidden_state_inferred",
            "formal_selection_inferred",
            "consent_inferred",
        )
        required_true = (
            "foundation_addendum_verified",
            "late_source_inserted_by_event_time",
            "frozen_knowledge_boundary_preserved",
            "prior_forecast_knowledge_time_preserved",
            "available_to_engine_at_preserved",
            "ingested_at_preserved",
            "event_origin_preserved",
            "runtime_eligibility_preserved",
            "historical_reconstruction_performed",
        )
        if (
            metadata.get("source_cluster") != "C05"
            or metadata.get("source_capability") != "CAP-090"
            or metadata.get("source_contract_class") != "EXPLICIT"
            or metadata.get("trigger") != "late historical source"
            or metadata.get("source_input")
            != "prior history + EventTime"
            or any(
                metadata.get(key) is not False
                for key in required_false
            )
            or any(
                metadata.get(key) is not True
                for key in required_true
            )
            or metadata.get("replay_reinference_owner")
            != "transaction 89"
        ):
            errors.append(
                "late_history_authority_boundary_mismatch"
            )

        return {
            "ok": not errors,
            "schema": LATE_HISTORY_RECONSTRUCTION_SCHEMA,
            "owner": "Historian/LateHistoryHandler",
            "reconstruction_id": reconstruction_id,
            "relation_id": item["relation_id"],
            "close_date": item["close_date"],
            "addendum_id": item["addendum_id"],
            "status": item["status"],
            "errors": errors,
            "authority": {
                "late_source_inserted_by_event_time": True,
                "prior_history_rewritten": False,
                "formal_freeze_rewritten": False,
                "prior_forecast_knowledge_time_preserved": True,
                "forecast_claims_rewritten": False,
                "source_evidence_mutated": False,
                "runtime_eligibility_preserved": True,
                "historical_reconstruction_performed": True,
                "reanalysis_performed": False,
                "live_lane_mutated": False,
                "hidden_state_inferred": False,
                "consent_inferred": False,
                "formal_selection_inferred": False,
            },
        }

    @staticmethod
    def _sampling_bias_assessment_item(
        row: Any,
    ) -> dict[str, Any]:
        item = dict(row)
        item["query"] = _decode(item.pop("query_json"), {})
        item["episode_ids"] = _decode(
            item.pop("episode_ids_json"),
            [],
        )
        item["diagnostics"] = _decode(
            item.pop("diagnostics_json"),
            {},
        )
        item["flags"] = _decode(item.pop("flags_json"), [])
        item["metadata"] = _decode(
            item.pop("metadata_json"),
            {},
        )
        item["schema"] = SAMPLING_BIAS_ASSESSMENT_SCHEMA
        item["owner"] = "Historian/CoverageReview"
        return item

    def _sampling_bias_projection(
        self,
        *,
        relation_id: str,
        episode_ids: list[str] | None,
        context_regime: str | None,
        domain: str | None,
        runtime_eligible_only: bool,
        explicit_episode_sample: bool | None = None,
    ) -> dict[str, Any]:
        requested_ids = [
            str(value or "").strip()
            for value in (episode_ids or [])
            if str(value or "").strip()
        ]
        requested_sample_mode = (
            bool(requested_ids)
            if explicit_episode_sample is None
            else bool(explicit_episode_sample)
        )
        if len(requested_ids) != len(set(requested_ids)):
            requested_ids = list(dict.fromkeys(requested_ids))
        if len(requested_ids) > 1000:
            raise ValueError(
                SAMPLING_BIAS_ASSESSMENT_ERROR
                + ": episode sample exceeds 1000"
            )

        patterns = self.query_patterns(
            relation_id,
            context_regime=context_regime,
            domain=domain,
            episode_ids=(requested_ids or None),
            limit=1000,
            runtime_eligible_only=runtime_eligible_only,
        )
        available = {
            str(item["episode_id"]): item
            for item in patterns["episodes"]
        }
        if requested_ids:
            missing = [
                episode_id
                for episode_id in requested_ids
                if episode_id not in available
            ]
            if missing:
                raise ValueError(
                    SAMPLING_BIAS_ASSESSMENT_ERROR
                    + ": requested episode not in selected source sample: "
                    + ",".join(sorted(missing))
                )
            selected = [
                available[episode_id]
                for episode_id in requested_ids
            ]
        else:
            selected = list(patterns["episodes"])

        selected.sort(
            key=lambda item: str(item["episode_id"])
        )
        sample_ids = [
            str(item["episode_id"])
            for item in selected
        ]
        episode_count = len(selected)

        independence_groups: dict[str, list[str]] = defaultdict(list)
        channel_counts: Counter[str] = Counter()
        modality_counts: Counter[str] = Counter()
        sampling_frame_counts: Counter[str] = Counter()
        source_ref_counts: Counter[str] = Counter()
        sampling_frame_missing = 0
        coverage_unspecified_episode_ids: list[str] = []
        coverage_keys: set[str] = set()

        for item in selected:
            independence_groups[
                str(item["independence_key"])
            ].append(str(item["episode_id"]))
            for channel in item["channels"]:
                channel_counts[str(channel)] += 1
            for modality in item["modalities"]:
                modality_counts[str(modality)] += 1
            sampling_frame = str(
                item.get("sampling_frame") or ""
            ).strip()
            if sampling_frame:
                sampling_frame_counts[sampling_frame] += 1
            else:
                sampling_frame_missing += 1
            for source_ref in {
                str(anchor.get("source_ref") or "")
                for anchor in item["source_anchors"]
            }:
                source_ref_counts[source_ref] += 1
            coverage = item.get("coverage") or {}
            if not coverage:
                coverage_unspecified_episode_ids.append(
                    str(item["episode_id"])
                )
            coverage_keys.update(
                str(key) for key in coverage.keys()
            )

        coverage_diagnostics: dict[str, dict[str, Any]] = {}
        for key in sorted(coverage_keys):
            reported_episodes = 0
            fully_known_episodes = 0
            partial_or_unknown_episodes = 0
            for item in selected:
                coverage = item.get("coverage") or {}
                row = coverage.get(key)
                if not isinstance(row, dict):
                    continue
                reported_episodes += 1
                reported = int(
                    row.get("reported_in_events") or 0
                )
                known = int(
                    row.get("known_or_present") or 0
                )
                if reported > 0 and known == reported:
                    fully_known_episodes += 1
                else:
                    partial_or_unknown_episodes += 1
            coverage_diagnostics[key] = {
                "reported_episode_count": reported_episodes,
                "fully_known_episode_count":
                    fully_known_episodes,
                "partial_or_unknown_episode_count":
                    partial_or_unknown_episodes,
                "missing_episode_count":
                    episode_count - reported_episodes,
            }

        def top_share(counter: Counter[str]) -> float:
            return (
                max(counter.values()) / episode_count
                if episode_count and counter
                else 0.0
            )

        top_channel_share = top_share(channel_counts)
        top_modality_share = top_share(modality_counts)
        top_source_ref_share = top_share(source_ref_counts)
        independent_anchor_count = len(independence_groups)

        flags: list[dict[str, Any]] = []
        if episode_count == 1000 and not requested_ids:
            flags.append(
                {
                    "code": "SAMPLE_LIMIT_REACHED",
                    "basis": "historian query returned the configured 1000 episode ceiling",
                }
            )
        if top_channel_share >= 0.80:
            flags.append(
                {
                    "code": "CHANNEL_CONCENTRATION",
                    "basis": "top channel represents at least 80% of sampled episodes",
                    "share": top_channel_share,
                }
            )
        if top_modality_share >= 0.80:
            flags.append(
                {
                    "code": "MODALITY_CONCENTRATION",
                    "basis": "top modality represents at least 80% of sampled episodes",
                    "share": top_modality_share,
                }
            )
        if independent_anchor_count < episode_count:
            flags.append(
                {
                    "code": "NON_INDEPENDENT_EPISODES",
                    "basis": "multiple sampled episodes share an independence key",
                    "episode_count": episode_count,
                    "independent_anchor_count":
                        independent_anchor_count,
                }
            )
        if sampling_frame_missing:
            flags.append(
                {
                    "code": "SAMPLING_FRAME_UNDECLARED",
                    "basis": "one or more sampled episodes have no declared sampling frame",
                    "episode_count": sampling_frame_missing,
                }
            )
        if coverage_unspecified_episode_ids:
            flags.append(
                {
                    "code": "COVERAGE_UNSPECIFIED",
                    "basis": "one or more sampled episodes have no coverage declaration",
                    "episode_ids":
                        sorted(coverage_unspecified_episode_ids),
                }
            )
        incomplete_coverage = {
            key: value
            for key, value in coverage_diagnostics.items()
            if (
                int(value["partial_or_unknown_episode_count"]) > 0
                or int(value["missing_episode_count"]) > 0
            )
        }
        if incomplete_coverage:
            flags.append(
                {
                    "code": "COVERAGE_INCOMPLETE",
                    "basis": "declared coverage is partial, unknown, or absent in part of the sampled episodes",
                    "coverage_keys":
                        sorted(incomplete_coverage.keys()),
                }
            )

        if not episode_count:
            status = "NO_EPISODE_SAMPLE"
        elif flags:
            status = "SAMPLING_BIAS_FLAGGED"
        else:
            status = "NO_CONFIGURED_SAMPLING_BIAS_FLAG"

        diagnostics = {
            "channel_episode_counts":
                dict(sorted(channel_counts.items())),
            "modality_episode_counts":
                dict(sorted(modality_counts.items())),
            "sampling_frame_episode_counts":
                dict(sorted(sampling_frame_counts.items())),
            "sampling_frame_missing_episode_count":
                sampling_frame_missing,
            "source_ref_episode_counts":
                dict(sorted(source_ref_counts.items())),
            "top_channel_share": top_channel_share,
            "top_modality_share": top_modality_share,
            "top_source_ref_share": top_source_ref_share,
            "independence_groups": {
                key: sorted(value)
                for key, value in sorted(
                    independence_groups.items()
                )
            },
            "coverage": coverage_diagnostics,
            "coverage_unspecified_episode_ids":
                sorted(coverage_unspecified_episode_ids),
            "configured_concentration_threshold": 0.80,
        }
        query = {
            "context_regime": context_regime,
            "domain": domain,
            "runtime_eligible_only":
                bool(runtime_eligible_only),
            "explicit_episode_sample":
                requested_sample_mode,
        }
        return {
            "query": query,
            "episode_ids": sample_ids,
            "diagnostics": diagnostics,
            "flags": flags,
            "episode_count": episode_count,
            "independent_anchor_count":
                independent_anchor_count,
            "flag_count": len(flags),
            "status": status,
        }

    @staticmethod
    def _sampling_bias_manifest_sha256(
        *,
        relation_id: str,
        projection: dict[str, Any],
    ) -> str:
        return hashlib.sha256(
            _json(
                {
                    "relation_id": relation_id,
                    "projection": projection,
                }
            ).encode("utf-8")
        ).hexdigest()

    @staticmethod
    def _sampling_bias_fingerprint(
        *,
        relation_id: str,
        sample_manifest_sha256: str,
        status: str,
        flags: list[dict[str, Any]],
    ) -> str:
        return hashlib.sha256(
            _json(
                {
                    "relation_id": relation_id,
                    "sample_manifest_sha256":
                        sample_manifest_sha256,
                    "status": status,
                    "flags": flags,
                }
            ).encode("utf-8")
        ).hexdigest()

    def assess_sampling_bias(
        self,
        *,
        relation_id: str,
        episode_ids: list[str] | None = None,
        context_regime: str | None = None,
        domain: str | None = None,
        runtime_eligible_only: bool = False,
        note: str = "",
        actor: str = "system",
    ) -> dict[str, Any]:
        relation_id = str(relation_id or "").strip()
        if not relation_id:
            raise ValueError(
                SAMPLING_BIAS_ASSESSMENT_ERROR
                + ": relation_id is required"
            )
        self.store.get_relation(relation_id)
        clean_context = (
            str(context_regime).strip().lower()
            if context_regime
            else None
        )
        clean_domain = (
            str(domain).strip().lower()
            if domain
            else None
        )
        projection = self._sampling_bias_projection(
            relation_id=relation_id,
            episode_ids=episode_ids,
            context_regime=clean_context,
            domain=clean_domain,
            runtime_eligible_only=bool(
                runtime_eligible_only
            ),
        )
        sample_manifest_sha256 = (
            self._sampling_bias_manifest_sha256(
                relation_id=relation_id,
                projection=projection,
            )
        )
        assessment_fingerprint = (
            self._sampling_bias_fingerprint(
                relation_id=relation_id,
                sample_manifest_sha256=
                    sample_manifest_sha256,
                status=projection["status"],
                flags=projection["flags"],
            )
        )

        with self.store.connect() as c:
            existing_rows = c.execute(
                """
                SELECT *
                FROM relational_sampling_bias_assessments
                WHERE relation_id=?
                  AND sample_manifest_sha256=?
                ORDER BY created_at ASC
                """,
                (
                    relation_id,
                    sample_manifest_sha256,
                ),
            ).fetchall()
        for row in existing_rows:
            item = self._sampling_bias_assessment_item(row)
            verification = self.verify_sampling_bias_assessment(
                item["assessment_id"]
            )
            if not verification["ok"]:
                raise RuntimeError(
                    SAMPLING_BIAS_ASSESSMENT_ERROR
                    + ": existing sampling-bias assessment "
                    "readback verification failed"
                )
            if (
                item["assessment_fingerprint"]
                == assessment_fingerprint
            ):
                item["verification"] = verification
                item["deduplicated"] = True
                return item

        assessment_id = (
            "rel-sampling-bias-" + uuid.uuid4().hex
        )
        metadata = {
            "source_cluster": "RC7 Historian",
            "source_capability": "CAP-091",
            "source_contract_class": "EXPLICIT",
            "trigger": "pattern inference",
            "source_input": "episode sample + coverage",
            "coverage_review_only": True,
            "configured_concentration_threshold": 0.80,
            "concentration_threshold_inherited_from_historian":
                True,
            "absence_of_flag_proves_representativeness":
                False,
            "sample_reweighted": False,
            "population_distribution_inferred": False,
            "missing_observation_counted_as_negative":
                False,
            "pattern_claim_promoted": False,
            "contradictory_examples_retrieved": False,
            "contradictory_example_owner": "transaction 88",
            "creates_evidence": False,
            "source_evidence_mutated": False,
            "historical_lane_mutated": False,
            "live_lane_mutated": False,
            "calibration_promoted": False,
            "hidden_state_inferred": False,
            "formal_selection_inferred": False,
            "consent_inferred": False,
        }
        with self.store.connect() as c:
            c.execute(
                """
                INSERT INTO relational_sampling_bias_assessments(
                    assessment_id,relation_id,query_json,
                    episode_ids_json,sample_manifest_sha256,
                    diagnostics_json,flags_json,episode_count,
                    independent_anchor_count,flag_count,status,
                    assessment_fingerprint,note,metadata_json,
                    created_at
                ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                """,
                (
                    assessment_id,
                    relation_id,
                    _json(projection["query"]),
                    _json(projection["episode_ids"]),
                    sample_manifest_sha256,
                    _json(projection["diagnostics"]),
                    _json(projection["flags"]),
                    projection["episode_count"],
                    projection["independent_anchor_count"],
                    projection["flag_count"],
                    projection["status"],
                    assessment_fingerprint,
                    str(note or "").strip()[:8000],
                    _json(metadata),
                    now(),
                ),
            )
            self.store._audit(
                c,
                relation_id,
                "HISTORIAN_SAMPLING_BIAS_ASSESSED",
                "historian_sampling_bias",
                assessment_id,
                actor=actor,
                payload={
                    "episode_count":
                        projection["episode_count"],
                    "independent_anchor_count":
                        projection[
                            "independent_anchor_count"
                        ],
                    "flag_codes": [
                        item["code"]
                        for item in projection["flags"]
                    ],
                    "status": projection["status"],
                },
            )
            row = c.execute(
                """
                SELECT *
                FROM relational_sampling_bias_assessments
                WHERE assessment_id=?
                """,
                (assessment_id,),
            ).fetchone()

        item = self._sampling_bias_assessment_item(row)
        verification = self.verify_sampling_bias_assessment(
            assessment_id
        )
        if not verification["ok"]:
            raise RuntimeError(
                SAMPLING_BIAS_ASSESSMENT_ERROR
                + ": sampling-bias readback verification failed"
            )
        item["verification"] = verification
        item["deduplicated"] = False
        return item

    def list_sampling_bias_assessments(
        self,
        relation_id: str,
        *,
        limit: int = 200,
    ) -> list[dict[str, Any]]:
        self.store.get_relation(relation_id)
        with self.store.connect() as c:
            rows = c.execute(
                """
                SELECT *
                FROM relational_sampling_bias_assessments
                WHERE relation_id=?
                ORDER BY created_at DESC
                LIMIT ?
                """,
                (
                    str(relation_id).strip(),
                    max(1, min(1000, int(limit))),
                ),
            ).fetchall()
        return [
            self._sampling_bias_assessment_item(row)
            for row in rows
        ]

    def verify_sampling_bias_assessment(
        self,
        assessment_id: str,
    ) -> dict[str, Any]:
        assessment_id = str(assessment_id or "").strip()
        with self.store.connect() as c:
            row = c.execute(
                """
                SELECT *
                FROM relational_sampling_bias_assessments
                WHERE assessment_id=?
                """,
                (assessment_id,),
            ).fetchone()
        if row is None:
            return {
                "ok": False,
                "schema": SAMPLING_BIAS_ASSESSMENT_SCHEMA,
                "errors": ["missing_sampling_bias_assessment"],
            }
        item = self._sampling_bias_assessment_item(row)
        errors: list[str] = []
        query = item.get("query") or {}
        try:
            projection = self._sampling_bias_projection(
                relation_id=item["relation_id"],
                episode_ids=item["episode_ids"],
                context_regime=query.get("context_regime"),
                domain=query.get("domain"),
                runtime_eligible_only=bool(
                    query.get("runtime_eligible_only")
                ),
                explicit_episode_sample=bool(
                    query.get("explicit_episode_sample")
                ),
            )
        except ValueError:
            return {
                "ok": False,
                "schema": SAMPLING_BIAS_ASSESSMENT_SCHEMA,
                "assessment_id": assessment_id,
                "errors": ["sampling_bias_projection_failed"],
            }

        for field in (
            "query",
            "episode_ids",
            "diagnostics",
            "flags",
            "episode_count",
            "independent_anchor_count",
            "flag_count",
            "status",
        ):
            if item[field] != projection[field]:
                errors.append(
                    "sampling_bias_" + field + "_mismatch"
                )

        expected_manifest = (
            self._sampling_bias_manifest_sha256(
                relation_id=item["relation_id"],
                projection=projection,
            )
        )
        if item["sample_manifest_sha256"] != expected_manifest:
            errors.append(
                "sampling_bias_sample_manifest_mismatch"
            )
        expected_fingerprint = (
            self._sampling_bias_fingerprint(
                relation_id=item["relation_id"],
                sample_manifest_sha256=expected_manifest,
                status=projection["status"],
                flags=projection["flags"],
            )
        )
        if (
            item["assessment_fingerprint"]
            != expected_fingerprint
        ):
            errors.append(
                "sampling_bias_assessment_fingerprint_mismatch"
            )

        metadata = item.get("metadata") or {}
        required_false = (
            "absence_of_flag_proves_representativeness",
            "sample_reweighted",
            "population_distribution_inferred",
            "missing_observation_counted_as_negative",
            "pattern_claim_promoted",
            "contradictory_examples_retrieved",
            "creates_evidence",
            "source_evidence_mutated",
            "historical_lane_mutated",
            "live_lane_mutated",
            "calibration_promoted",
            "hidden_state_inferred",
            "formal_selection_inferred",
            "consent_inferred",
        )
        required_true = (
            "coverage_review_only",
            "concentration_threshold_inherited_from_historian",
        )
        if (
            metadata.get("source_cluster") != "RC7 Historian"
            or metadata.get("source_capability") != "CAP-091"
            or metadata.get("source_contract_class") != "EXPLICIT"
            or metadata.get("trigger") != "pattern inference"
            or metadata.get("source_input")
            != "episode sample + coverage"
            or float(
                metadata.get(
                    "configured_concentration_threshold",
                    -1.0,
                )
            ) != 0.80
            or any(
                metadata.get(key) is not False
                for key in required_false
            )
            or any(
                metadata.get(key) is not True
                for key in required_true
            )
            or metadata.get("contradictory_example_owner")
            != "transaction 88"
        ):
            errors.append(
                "sampling_bias_authority_boundary_mismatch"
            )

        return {
            "ok": not errors,
            "schema": SAMPLING_BIAS_ASSESSMENT_SCHEMA,
            "owner": "Historian/CoverageReview",
            "assessment_id": assessment_id,
            "relation_id": item["relation_id"],
            "status": item["status"],
            "flag_count": item["flag_count"],
            "errors": errors,
            "authority": {
                "absence_of_flag_proves_representativeness":
                    False,
                "sample_reweighted": False,
                "population_distribution_inferred": False,
                "missing_observation_counted_as_negative":
                    False,
                "pattern_claim_promoted": False,
                "creates_evidence": False,
                "historical_lane_mutated": False,
                "live_lane_mutated": False,
                "hidden_state_inferred": False,
                "consent_inferred": False,
                "formal_selection_inferred": False,
            },
        }

    @staticmethod
    def _mode_boundary_item(row: Any) -> dict[str, Any]:
        item = dict(row)
        item["decision_manifest"] = _decode(
            item.pop("decision_manifest_json"),
            {},
        )
        item["decision_ids"] = _decode(
            item.pop("decision_ids_json"),
            [],
        )
        item["metadata"] = _decode(
            item.pop("metadata_json"),
            {},
        )
        item["schema"] = MODE_BOUNDARY_SCHEMA
        item["owner"] = "Historian/ModeBoundary"
        return item

    @staticmethod
    def _mode_boundary_manifest_sha256(
        *,
        relation_id: str,
        requested_mode: str,
        through_sequence: int | None,
        knowledge_cutoff: str | None,
        prior_decision_id: str | None,
        replay_fingerprint: str | None,
        decision_manifest: dict[str, Any],
        decision_ids: list[str],
    ) -> str:
        payload = {
            "relation_id": relation_id,
            "requested_mode": requested_mode,
            "through_sequence": through_sequence,
            "knowledge_cutoff": knowledge_cutoff,
            "prior_decision_id": prior_decision_id,
            "replay_fingerprint": replay_fingerprint,
            "decision_manifest": decision_manifest,
            "decision_ids": decision_ids,
        }
        return hashlib.sha256(
            _json(payload).encode("utf-8")
        ).hexdigest()

    @staticmethod
    def _mode_boundary_fingerprint(
        *,
        source_manifest_sha256: str,
        status: str,
        metadata: dict[str, Any],
    ) -> str:
        return hashlib.sha256(
            _json(
                {
                    "source_manifest_sha256":
                        source_manifest_sha256,
                    "status": status,
                    "metadata": metadata,
                }
            ).encode("utf-8")
        ).hexdigest()

    @staticmethod
    def _mode_boundary_prior_manifest(
        prior: dict[str, Any],
    ) -> dict[str, Any]:
        return {
            "decision_id": prior["decision_id"],
            "event_id": prior.get("event_id"),
            "engine": prior["engine"],
            "decision_kind": prior["decision_kind"],
            "version": int(prior["version"]),
            "record_schema": prior.get("record_schema"),
            "decision_schema": prior.get("decision_schema"),
            "model_epoch": prior.get("model_epoch"),
            "architecture_version": prior.get(
                "architecture_version"
            ),
            "record_fingerprint": prior.get(
                "record_fingerprint"
            ),
            "supersedes_decision_id": prior.get(
                "supersedes_decision_id"
            ),
            "accepted": bool(prior.get("accepted")),
        }

    def assess_mode_boundary(
        self,
        *,
        relation_id: str,
        requested_mode: str,
        through_sequence: int | None = None,
        knowledge_cutoff: str | None = None,
        prior_decision_id: str | None = None,
        note: str = "",
        actor: str = "system",
    ) -> dict[str, Any]:
        relation_id = str(relation_id or "").strip()
        requested_mode = str(
            requested_mode or ""
        ).strip().lower()
        prior_decision_id = (
            str(prior_decision_id or "").strip()
            or None
        )
        if not relation_id:
            raise ValueError(
                MODE_BOUNDARY_ERROR + ": relation_id is required"
            )
        if requested_mode not in {"replay", "reanalysis"}:
            raise ValueError(
                MODE_BOUNDARY_ERROR
                + ": requested_mode must be explicit replay or reanalysis; "
                "reinference is not an executable mode"
            )
        self.store.get_relation(relation_id)

        effective_sequence: int | None = None
        effective_cutoff: str | None = None
        replay_fingerprint: str | None = None
        decision_manifest: dict[str, Any]
        decision_ids: list[str]
        metadata = {
            "source_cluster": "RC7",
            "source_capability": "CAP-248",
            "source_contract_class": "EXPLICIT",
            "trigger": "historical rerun",
            "source_input": "mode request + decision store",
            "mode_request_must_be_explicit": True,
            "implicit_reinference_allowed": False,
            "mode_switch_is_implicit": False,
            "creates_evidence": False,
            "source_evidence_mutated": False,
            "historical_lane_mutated": False,
            "live_lane_mutated": False,
            "calibration_auto_changed": False,
            "snapshot_auto_changed": False,
            "formal_selection_inferred": False,
            "consent_inferred": False,
            "hidden_state_inferred": False,
        }

        if requested_mode == "replay":
            if prior_decision_id is not None:
                raise ValueError(
                    MODE_BOUNDARY_ERROR
                    + ": replay does not accept prior_decision_id"
                )
            with self.store.connect() as c:
                row = c.execute(
                    """
                    SELECT MAX(ingest_sequence) AS max_sequence
                    FROM evidence_events
                    WHERE relation_id=?
                    """,
                    (relation_id,),
                ).fetchone()
            current_sequence = int(
                row["max_sequence"] or 0
            )
            if through_sequence is None:
                effective_sequence = current_sequence
            else:
                effective_sequence = int(through_sequence)
                if effective_sequence < 0:
                    raise ValueError(
                        MODE_BOUNDARY_ERROR
                        + ": through_sequence must be non-negative"
                    )
                if effective_sequence > current_sequence:
                    raise ValueError(
                        MODE_BOUNDARY_ERROR
                        + ": through_sequence exceeds current relation horizon"
                    )
            effective_cutoff = (
                str(knowledge_cutoff or "").strip()
                or now()
            )
            replay = self.store.replay(
                relation_id,
                through_sequence=effective_sequence,
                knowledge_cutoff=effective_cutoff,
            )
            replay_fingerprint = replay[
                "replay_fingerprint"
            ]
            decision_ids = [
                str(item["decision_id"])
                for item in replay["decisions"]
            ]
            decision_manifest = {
                "mode": "replay",
                "version_manifest":
                    replay["version_manifest"],
                "horizon": replay["horizon"],
                "policy": replay["policy"],
                "exclusions": replay["exclusions"],
            }
            status = "REPLAY_FROZEN_DECISIONS"
            metadata.update(
                {
                    "replay_read_only": True,
                    "replay_uses_frozen_decisions": True,
                    "replay_reinference_performed": False,
                    "replay_recalibration_performed": False,
                    "replay_live_state_mutated": False,
                    "replay_event_horizon_frozen": True,
                    "replay_knowledge_cutoff_frozen": True,
                    "new_interpretation_created": False,
                    "new_interpretation_requires_explicit_reanalysis":
                        True,
                    "reanalysis_validation_required": False,
                    "reanalysis_new_version_required": False,
                }
            )
        else:
            if through_sequence is not None or knowledge_cutoff:
                raise ValueError(
                    MODE_BOUNDARY_ERROR
                    + ": reanalysis mode does not accept replay horizons"
                )
            if prior_decision_id is None:
                raise ValueError(
                    MODE_BOUNDARY_ERROR
                    + ": reanalysis requires prior_decision_id"
                )
            with self.store.connect() as c:
                row = c.execute(
                    """
                    SELECT * FROM derived_decisions
                    WHERE relation_id=? AND decision_id=?
                    """,
                    (
                        relation_id,
                        prior_decision_id,
                    ),
                ).fetchone()
            if row is None:
                raise KeyError(prior_decision_id)
            prior = self.store._decision(row)
            if (
                not prior["accepted"]
                or not prior["active"]
            ):
                raise ValueError(
                    MODE_BOUNDARY_ERROR
                    + ": reanalysis requires the active accepted "
                    "prior decision"
                )
            decision_manifest = {
                "mode": "reanalysis",
                "prior_decision":
                    self._mode_boundary_prior_manifest(
                        prior
                    ),
                "active_at_assessment": True,
                "required_transition": {
                    "owning_engine_validation": True,
                    "changed_model_schema_or_architecture": True,
                    "new_derived_decision_version": True,
                    "explicit_supersession_link": True,
                    "raw_source_rewrite": False,
                    "automatic_calibration": False,
                    "automatic_snapshot_rewrite": False,
                    "automatic_live_state_mutation": False,
                },
            }
            decision_ids = [prior_decision_id]
            status = (
                "REANALYSIS_EXPLICIT_VERSIONING_REQUIRED"
            )
            metadata.update(
                {
                    "replay_read_only": False,
                    "replay_uses_frozen_decisions": False,
                    "replay_reinference_performed": False,
                    "replay_recalibration_performed": False,
                    "replay_live_state_mutated": False,
                    "replay_event_horizon_frozen": False,
                    "replay_knowledge_cutoff_frozen": False,
                    "new_interpretation_created": False,
                    "new_interpretation_requires_explicit_reanalysis":
                        True,
                    "reanalysis_validation_required": True,
                    "reanalysis_validation_owner":
                        prior["engine"],
                    "reanalysis_new_version_required": True,
                    "reanalysis_executed_by_boundary": False,
                }
            )

        source_manifest_sha256 = (
            self._mode_boundary_manifest_sha256(
                relation_id=relation_id,
                requested_mode=requested_mode,
                through_sequence=effective_sequence,
                knowledge_cutoff=effective_cutoff,
                prior_decision_id=prior_decision_id,
                replay_fingerprint=replay_fingerprint,
                decision_manifest=decision_manifest,
                decision_ids=decision_ids,
            )
        )
        boundary_fingerprint = (
            self._mode_boundary_fingerprint(
                source_manifest_sha256=
                    source_manifest_sha256,
                status=status,
                metadata=metadata,
            )
        )

        with self.store.connect() as c:
            existing_rows = c.execute(
                """
                SELECT *
                FROM relational_historian_mode_boundaries
                WHERE relation_id=?
                  AND requested_mode=?
                  AND through_sequence IS ?
                  AND knowledge_cutoff IS ?
                  AND prior_decision_id IS ?
                ORDER BY created_at ASC
                """,
                (
                    relation_id,
                    requested_mode,
                    effective_sequence,
                    effective_cutoff,
                    prior_decision_id,
                ),
            ).fetchall()
        for row in existing_rows:
            item = self._mode_boundary_item(row)
            verification = self.verify_mode_boundary(
                item["boundary_id"]
            )
            if not verification["ok"]:
                raise RuntimeError(
                    MODE_BOUNDARY_ERROR
                    + ": existing mode-boundary readback "
                    "verification failed"
                )
            item["verification"] = verification
            item["deduplicated"] = True
            return item

        boundary_id = (
            "rel-mode-boundary-" + uuid.uuid4().hex
        )
        with self.store.connect() as c:
            c.execute(
                """
                INSERT INTO relational_historian_mode_boundaries(
                    boundary_id,relation_id,requested_mode,
                    through_sequence,knowledge_cutoff,
                    prior_decision_id,source_manifest_sha256,
                    replay_fingerprint,decision_manifest_json,
                    decision_ids_json,status,boundary_fingerprint,
                    note,metadata_json,created_at
                ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                """,
                (
                    boundary_id,
                    relation_id,
                    requested_mode,
                    effective_sequence,
                    effective_cutoff,
                    prior_decision_id,
                    source_manifest_sha256,
                    replay_fingerprint,
                    _json(decision_manifest),
                    _json(decision_ids),
                    status,
                    boundary_fingerprint,
                    str(note or "").strip()[:8000],
                    _json(metadata),
                    now(),
                ),
            )
            self.store._audit(
                c,
                relation_id,
                "HISTORIAN_MODE_BOUNDARY_ASSESSED",
                "historian_mode_boundary",
                boundary_id,
                actor=actor,
                payload={
                    "requested_mode": requested_mode,
                    "through_sequence":
                        effective_sequence,
                    "knowledge_cutoff":
                        effective_cutoff,
                    "prior_decision_id":
                        prior_decision_id,
                    "status": status,
                    "implicit_reinference_allowed":
                        False,
                },
            )
            row = c.execute(
                """
                SELECT *
                FROM relational_historian_mode_boundaries
                WHERE boundary_id=?
                """,
                (boundary_id,),
            ).fetchone()

        item = self._mode_boundary_item(row)
        verification = self.verify_mode_boundary(
            boundary_id
        )
        if not verification["ok"]:
            raise RuntimeError(
                MODE_BOUNDARY_ERROR
                + ": mode-boundary readback verification failed"
            )
        item["verification"] = verification
        item["deduplicated"] = False
        return item

    def list_mode_boundaries(
        self,
        relation_id: str,
        *,
        requested_mode: str | None = None,
        limit: int = 200,
    ) -> list[dict[str, Any]]:
        self.store.get_relation(relation_id)
        where = ["relation_id=?"]
        args: list[Any] = [str(relation_id).strip()]
        if requested_mode:
            mode = str(requested_mode).strip().lower()
            if mode not in {"replay", "reanalysis"}:
                raise ValueError(
                    MODE_BOUNDARY_ERROR
                    + ": requested_mode must be replay or reanalysis"
                )
            where.append("requested_mode=?")
            args.append(mode)
        args.append(max(1, min(1000, int(limit))))
        with self.store.connect() as c:
            rows = c.execute(
                f"""
                SELECT *
                FROM relational_historian_mode_boundaries
                WHERE {" AND ".join(where)}
                ORDER BY created_at DESC
                LIMIT ?
                """,
                tuple(args),
            ).fetchall()
        return [
            self._mode_boundary_item(row)
            for row in rows
        ]

    def verify_mode_boundary(
        self,
        boundary_id: str,
    ) -> dict[str, Any]:
        boundary_id = str(boundary_id or "").strip()
        with self.store.connect() as c:
            row = c.execute(
                """
                SELECT *
                FROM relational_historian_mode_boundaries
                WHERE boundary_id=?
                """,
                (boundary_id,),
            ).fetchone()
        if row is None:
            return {
                "ok": False,
                "schema": MODE_BOUNDARY_SCHEMA,
                "errors": ["missing_mode_boundary"],
            }
        item = self._mode_boundary_item(row)
        errors: list[str] = []
        mode = item["requested_mode"]

        if mode == "replay":
            expected_manifest = item["decision_manifest"]
            expected_ids = item["decision_ids"]
            expected_replay_fingerprint = item["replay_fingerprint"]
            expected_status = "REPLAY_FROZEN_DECISIONS"
            if item["prior_decision_id"] is not None:
                errors.append(
                    "replay_prior_decision_boundary_mismatch"
                )
            if (
                not isinstance(expected_manifest, dict)
                or expected_manifest.get("mode") != "replay"
                or not isinstance(
                    expected_manifest.get("version_manifest"), dict
                )
                or not isinstance(expected_manifest.get("horizon"), dict)
                or not isinstance(expected_manifest.get("policy"), dict)
                or not isinstance(expected_manifest.get("exclusions"), dict)
                or not isinstance(expected_ids, list)
                or not expected_replay_fingerprint
            ):
                errors.append(
                    "mode_boundary_frozen_replay_manifest_invalid"
                )
        elif mode == "reanalysis":
            if (
                item["through_sequence"] is not None
                or item["knowledge_cutoff"] is not None
                or not item["prior_decision_id"]
            ):
                errors.append(
                    "reanalysis_horizon_boundary_mismatch"
                )
            with self.store.connect() as c:
                prior_row = c.execute(
                    """
                    SELECT * FROM derived_decisions
                    WHERE relation_id=? AND decision_id=?
                    """,
                    (
                        item["relation_id"],
                        item["prior_decision_id"],
                    ),
                ).fetchone()
            if prior_row is None:
                return {
                    "ok": False,
                    "schema": MODE_BOUNDARY_SCHEMA,
                    "boundary_id": boundary_id,
                    "errors": [
                        "mode_boundary_prior_decision_missing"
                    ],
                }
            prior = self.store._decision(prior_row)
            expected_manifest = {
                "mode": "reanalysis",
                "prior_decision":
                    self._mode_boundary_prior_manifest(
                        prior
                    ),
                "active_at_assessment": True,
                "required_transition": {
                    "owning_engine_validation": True,
                    "changed_model_schema_or_architecture": True,
                    "new_derived_decision_version": True,
                    "explicit_supersession_link": True,
                    "raw_source_rewrite": False,
                    "automatic_calibration": False,
                    "automatic_snapshot_rewrite": False,
                    "automatic_live_state_mutation": False,
                },
            }
            expected_ids = [
                str(item["prior_decision_id"])
            ]
            expected_replay_fingerprint = None
            expected_status = (
                "REANALYSIS_EXPLICIT_VERSIONING_REQUIRED"
            )
        else:
            return {
                "ok": False,
                "schema": MODE_BOUNDARY_SCHEMA,
                "boundary_id": boundary_id,
                "errors": ["unsupported_mode_boundary_mode"],
            }

        expected_source_hash = (
            self._mode_boundary_manifest_sha256(
                relation_id=item["relation_id"],
                requested_mode=mode,
                through_sequence=item[
                    "through_sequence"
                ],
                knowledge_cutoff=item[
                    "knowledge_cutoff"
                ],
                prior_decision_id=item[
                    "prior_decision_id"
                ],
                replay_fingerprint=
                    expected_replay_fingerprint,
                decision_manifest=expected_manifest,
                decision_ids=expected_ids,
            )
        )
        if item["decision_manifest"] != expected_manifest:
            errors.append(
                "mode_boundary_decision_manifest_mismatch"
            )
        if item["decision_ids"] != expected_ids:
            errors.append(
                "mode_boundary_decision_ids_mismatch"
            )
        if (
            item["replay_fingerprint"]
            != expected_replay_fingerprint
        ):
            errors.append(
                "mode_boundary_replay_fingerprint_mismatch"
            )
        if item["status"] != expected_status:
            errors.append("mode_boundary_status_mismatch")
        if (
            item["source_manifest_sha256"]
            != expected_source_hash
        ):
            errors.append(
                "mode_boundary_source_manifest_mismatch"
            )

        metadata = item.get("metadata") or {}
        common_true = (
            "mode_request_must_be_explicit",
        )
        common_false = (
            "implicit_reinference_allowed",
            "mode_switch_is_implicit",
            "creates_evidence",
            "source_evidence_mutated",
            "historical_lane_mutated",
            "live_lane_mutated",
            "calibration_auto_changed",
            "snapshot_auto_changed",
            "formal_selection_inferred",
            "consent_inferred",
            "hidden_state_inferred",
            "replay_reinference_performed",
            "replay_recalibration_performed",
            "replay_live_state_mutated",
            "new_interpretation_created",
        )
        if (
            metadata.get("source_cluster") != "RC7"
            or metadata.get("source_capability")
            != "CAP-248"
            or metadata.get("source_contract_class")
            != "EXPLICIT"
            or metadata.get("trigger")
            != "historical rerun"
            or metadata.get("source_input")
            != "mode request + decision store"
            or any(
                metadata.get(key) is not True
                for key in common_true
            )
            or any(
                metadata.get(key) is not False
                for key in common_false
            )
        ):
            errors.append(
                "mode_boundary_authority_boundary_mismatch"
            )

        if mode == "replay":
            replay_true = (
                "replay_read_only",
                "replay_uses_frozen_decisions",
                "replay_event_horizon_frozen",
                "replay_knowledge_cutoff_frozen",
                "new_interpretation_requires_explicit_reanalysis",
            )
            replay_false = (
                "reanalysis_validation_required",
                "reanalysis_new_version_required",
            )
            if (
                any(
                    metadata.get(key) is not True
                    for key in replay_true
                )
                or any(
                    metadata.get(key) is not False
                    for key in replay_false
                )
            ):
                errors.append(
                    "mode_boundary_replay_policy_mismatch"
                )
        else:
            if (
                metadata.get(
                    "new_interpretation_requires_explicit_reanalysis"
                ) is not True
                or metadata.get(
                    "reanalysis_validation_required"
                ) is not True
                or metadata.get(
                    "reanalysis_new_version_required"
                ) is not True
                or metadata.get(
                    "reanalysis_executed_by_boundary"
                ) is not False
                or metadata.get(
                    "reanalysis_validation_owner"
                )
                != expected_manifest[
                    "prior_decision"
                ]["engine"]
            ):
                errors.append(
                    "mode_boundary_reanalysis_policy_mismatch"
                )

        expected_fingerprint = (
            self._mode_boundary_fingerprint(
                source_manifest_sha256=
                    expected_source_hash,
                status=expected_status,
                metadata=metadata,
            )
        )
        if (
            item["boundary_fingerprint"]
            != expected_fingerprint
        ):
            errors.append(
                "mode_boundary_fingerprint_mismatch"
            )

        return {
            "ok": not errors,
            "schema": MODE_BOUNDARY_SCHEMA,
            "owner": "Historian/ModeBoundary",
            "boundary_id": boundary_id,
            "relation_id": item["relation_id"],
            "requested_mode": mode,
            "status": item["status"],
            "errors": errors,
            "authority": {
                "implicit_reinference_allowed": False,
                "mode_switch_is_implicit": False,
                "creates_evidence": False,
                "historical_lane_mutated": False,
                "live_lane_mutated": False,
                "calibration_auto_changed": False,
                "snapshot_auto_changed": False,
            },
        }

    @staticmethod
    def _growth_tracker_source_guard_item(
        row: Any,
    ) -> dict[str, Any]:
        item = dict(row)
        item["source_projection"] = _decode(
            item.pop("source_projection_json"),
            {},
        )
        item["indexed_event_ids"] = _decode(
            item.pop("indexed_event_ids_json"),
            [],
        )
        item["metadata"] = _decode(
            item.pop("metadata_json"),
            {},
        )
        item["schema"] = GROWTH_TRACKER_SOURCE_GUARD_SCHEMA
        item["owner"] = "Historian/SourceGuard"
        return item

    @staticmethod
    def _growth_source_event_class(
        row: Any,
    ) -> str | None:
        metadata = _decode(row["metadata_json"], {})
        if not isinstance(metadata, dict):
            metadata = {}
        package = (
            metadata.get("package")
            if isinstance(metadata.get("package"), dict)
            else {}
        )
        artifact_class = str(
            package.get("artifact_class")
            or metadata.get("artifact_class")
            or ""
        ).strip().upper()
        source_class = str(
            package.get("source_class")
            or metadata.get("source_class")
            or ""
        ).strip().upper()
        relative_path = str(
            package.get("project_relative_path")
            or metadata.get("project_relative_path")
            or metadata.get("relative_path")
            or row["source_ref"]
            or ""
        ).replace("\\", "/")
        filename = relative_path.rsplit("/", 1)[-1].casefold()

        if (
            filename.startswith("daily growth tracker ")
            or source_class
            in {
                "GROWTH_TRACKER_NARRATIVE",
                "DAILY_GROWTH_TRACKER_NARRATIVE",
            }
        ):
            return "growth_tracker_narrative"
        if (
            artifact_class == "GROWTH_ENGINE_RUNTIME_OR_CONFIG"
            or source_class
            in {
                "GROWTH_REPAIR_RUNTIME",
                "GROWTH_RUNTIME",
                "GROWTH_ENGINE_RUNTIME_OR_CONFIG",
            }
            or relative_path.casefold().startswith(
                "growth engine runtime/"
            )
        ):
            return "growth_runtime"
        return None

    def _indexed_growth_sources(
        self,
        relation_id: str,
        *,
        local_date: str,
        through_sequence: int,
    ) -> list[dict[str, Any]]:
        with self.store.connect() as c:
            rows = c.execute(
                """
                SELECT * FROM evidence_events
                WHERE relation_id=?
                  AND ingest_sequence<=?
                  AND substr(event_time,1,10)=?
                ORDER BY ingest_sequence,event_id
                """,
                (
                    relation_id,
                    int(through_sequence),
                    local_date,
                ),
            ).fetchall()
        result: list[dict[str, Any]] = []
        for row in rows:
            source_class = self._growth_source_event_class(row)
            if source_class is None:
                continue
            result.append(
                {
                    "event_id": str(row["event_id"]),
                    "ingest_sequence": int(
                        row["ingest_sequence"]
                    ),
                    "source_class": source_class,
                    "source_kind": str(row["source_kind"]),
                    "source_ref": str(row["source_ref"]),
                    "source_revision_id": str(
                        row["source_revision_id"]
                    ),
                    "evidence_unit_id": str(
                        row["evidence_unit_id"]
                    ),
                    "runtime_eligible": bool(
                        row["runtime_eligible"]
                    ),
                }
            )
        return result

    @staticmethod
    def _growth_tracker_source_guard_manifest_sha256(
        *,
        relation_id: str,
        local_date: str,
        through_sequence: int,
        source_projection: dict[str, Any],
        indexed_event_ids: list[str],
    ) -> str:
        return hashlib.sha256(
            _json(
                {
                    "relation_id": relation_id,
                    "local_date": local_date,
                    "inventory_cutoff":
                        GROWTH_TRACKER_SOURCE_INVENTORY_CUTOFF,
                    "through_sequence": int(
                        through_sequence
                    ),
                    "source_projection": source_projection,
                    "indexed_event_ids":
                        indexed_event_ids,
                }
            ).encode("utf-8")
        ).hexdigest()

    @staticmethod
    def _growth_tracker_source_guard_fingerprint(
        *,
        source_manifest_sha256: str,
        status: str,
        metadata: dict[str, Any],
    ) -> str:
        return hashlib.sha256(
            _json(
                {
                    "source_manifest_sha256":
                        source_manifest_sha256,
                    "status": status,
                    "metadata": metadata,
                }
            ).encode("utf-8")
        ).hexdigest()

    def _growth_tracker_source_guard_projection(
        self,
        relation_id: str,
        *,
        local_date: str,
        through_sequence: int,
    ) -> tuple[
        dict[str, Any],
        list[str],
        int,
        int,
        str,
        dict[str, Any],
    ]:
        known = GROWTH_TRACKER_SOURCE_GAPS.get(
            local_date
        )
        indexed = self._indexed_growth_sources(
            relation_id,
            local_date=local_date,
            through_sequence=through_sequence,
        )
        indexed_narrative = [
            item
            for item in indexed
            if item["source_class"]
            == "growth_tracker_narrative"
        ]
        indexed_runtime = [
            item
            for item in indexed
            if item["source_class"] == "growth_runtime"
        ]

        if known is not None:
            runtime_artifacts = [
                dict(item)
                for item in known["runtime_artifacts"]
            ]
            narrative_source_count = 0
            runtime_source_count = len(
                runtime_artifacts
            )
            status = (
                "SOURCE_GAP_RECOVERY_REQUIRES_RECONCILIATION"
                if indexed_narrative
                else "MISSING_NARRATIVE_RUNTIME_AVAILABLE"
            )
            narrative_status = (
                "ORIGINAL_MISSING_AT_AUDIT_CUTOFF"
            )
            runtime_inventory_status = (
                "AVAILABLE_IN_SOURCE_INVENTORY"
                if runtime_artifacts
                else "NO_RUNTIME_SOURCE_IN_INVENTORY"
            )
        else:
            runtime_artifacts = []
            narrative_source_count = 0
            runtime_source_count = 0
            status = "NO_MIGRATED_SOURCE_GAP_ASSERTION"
            narrative_status = "UNKNOWN_NOT_ASSERTED"
            runtime_inventory_status = "UNKNOWN_NOT_ASSERTED"

        source_projection = {
            "source_audit": {
                "capability": "CAP-253",
                "source":
                    "Growth_Repair_Conversation_Supplement_2026-09-27",
                "inventory_support":
                    "05_GROWTH_REPAIR_INDEX.csv",
                "source_recovery_register":
                    "Volume_I_Source_Recovery_Register.md",
                "inventory_cutoff":
                    GROWTH_TRACKER_SOURCE_INVENTORY_CUTOFF,
            },
            "query": {
                "local_date": local_date,
                "through_sequence": int(
                    through_sequence
                ),
            },
            "growth_tracker_narrative": {
                "status": narrative_status,
                "source_count":
                    narrative_source_count,
                "fabricated": False,
                "indexed_recovery_events":
                    indexed_narrative,
            },
            "growth_runtime": {
                "inventory_status":
                    runtime_inventory_status,
                "source_count": runtime_source_count,
                "artifacts": runtime_artifacts,
                "indexed_events": indexed_runtime,
            },
            "distinction": {
                "runtime_artifacts_are_separate_source_class":
                    True,
                "runtime_artifacts_fill_narrative_gap":
                    False,
                "missing_narrative_becomes_runtime_narrative":
                    False,
                "absence_outside_registered_gap_proves_missing":
                    False,
                "source_recovery_requires_explicit_reconciliation":
                    True,
            },
        }
        indexed_event_ids = [
            item["event_id"]
            for item in indexed
        ]
        metadata = {
            "source_cluster":
                "Growth_Repair_Conversation_Supplement_2026-09-27",
            "source_capability": "CAP-253",
            "source_contract_class": "EXPLICIT",
            "work_type": "SAFETY/DATA",
            "owner": "Historian/SourceGuard",
            "missing_source_becomes_unknown_no_data":
                True,
            "source_gap_preserved": known is not None,
            "runtime_artifact_promoted_to_narrative":
                False,
            "runtime_state_synthesizes_missing_narrative":
                False,
            "indexed_recovery_auto_rewrites_audit_gap":
                False,
            "creates_evidence": False,
            "source_evidence_mutated": False,
            "runtime_eligibility_changed": False,
            "historical_lane_mutated": False,
            "live_lane_mutated": False,
            "counterpart_state_mutated": False,
            "thor_state_is_counterpart_state": False,
            "hidden_state_inferred": False,
            "formal_selection_inferred": False,
            "consent_inferred": False,
        }
        return (
            source_projection,
            indexed_event_ids,
            narrative_source_count,
            runtime_source_count,
            status,
            metadata,
        )

    def assess_growth_tracker_source_guard(
        self,
        *,
        relation_id: str,
        local_date: str,
        through_sequence: int | None = None,
        note: str = "",
        actor: str = "system",
    ) -> dict[str, Any]:
        relation_id = str(relation_id or "").strip()
        local_date = str(local_date or "").strip()
        if not relation_id or not local_date:
            raise ValueError(
                GROWTH_TRACKER_SOURCE_GUARD_ERROR
                + ": relation_id and local_date are required"
            )
        try:
            parsed_date = datetime.date.fromisoformat(
                local_date
            )
        except ValueError as exc:
            raise ValueError(
                GROWTH_TRACKER_SOURCE_GUARD_ERROR
                + ": local_date must be YYYY-MM-DD"
            ) from exc
        local_date = parsed_date.isoformat()
        self.store.get_relation(relation_id)

        with self.store.connect() as c:
            row = c.execute(
                """
                SELECT MAX(ingest_sequence) AS max_sequence
                FROM evidence_events
                WHERE relation_id=?
                """,
                (relation_id,),
            ).fetchone()
        current_sequence = int(row["max_sequence"] or 0)
        effective_sequence = (
            current_sequence
            if through_sequence is None
            else int(through_sequence)
        )
        if effective_sequence < 0:
            raise ValueError(
                GROWTH_TRACKER_SOURCE_GUARD_ERROR
                + ": through_sequence must be non-negative"
            )
        if effective_sequence > current_sequence:
            raise ValueError(
                GROWTH_TRACKER_SOURCE_GUARD_ERROR
                + ": through_sequence exceeds current relation horizon"
            )

        (
            source_projection,
            indexed_event_ids,
            narrative_source_count,
            runtime_source_count,
            status,
            metadata,
        ) = self._growth_tracker_source_guard_projection(
            relation_id,
            local_date=local_date,
            through_sequence=effective_sequence,
        )
        source_manifest_sha256 = (
            self._growth_tracker_source_guard_manifest_sha256(
                relation_id=relation_id,
                local_date=local_date,
                through_sequence=effective_sequence,
                source_projection=source_projection,
                indexed_event_ids=indexed_event_ids,
            )
        )
        assessment_fingerprint = (
            self._growth_tracker_source_guard_fingerprint(
                source_manifest_sha256=
                    source_manifest_sha256,
                status=status,
                metadata=metadata,
            )
        )

        with self.store.connect() as c:
            rows = c.execute(
                """
                SELECT *
                FROM relational_growth_tracker_source_guards
                WHERE assessment_fingerprint=?
                ORDER BY created_at ASC
                """,
                (assessment_fingerprint,),
            ).fetchall()
        for row in rows:
            item = self._growth_tracker_source_guard_item(
                row
            )
            verification = (
                self.verify_growth_tracker_source_guard(
                    item["assessment_id"]
                )
            )
            if not verification["ok"]:
                raise RuntimeError(
                    GROWTH_TRACKER_SOURCE_GUARD_ERROR
                    + ": existing source-guard readback verification failed"
                )
            item["verification"] = verification
            item["deduplicated"] = True
            return item

        assessment_id = (
            "rel-growth-source-guard-"
            + uuid.uuid4().hex
        )
        with self.store.connect() as c:
            c.execute(
                """
                INSERT INTO relational_growth_tracker_source_guards(
                    assessment_id,relation_id,local_date,
                    inventory_cutoff,through_sequence,
                    source_manifest_sha256,source_projection_json,
                    indexed_event_ids_json,narrative_source_count,
                    runtime_source_count,status,
                    assessment_fingerprint,note,metadata_json,
                    created_at
                ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                """,
                (
                    assessment_id,
                    relation_id,
                    local_date,
                    GROWTH_TRACKER_SOURCE_INVENTORY_CUTOFF,
                    effective_sequence,
                    source_manifest_sha256,
                    _json(source_projection),
                    _json(indexed_event_ids),
                    narrative_source_count,
                    runtime_source_count,
                    status,
                    assessment_fingerprint,
                    str(note or "").strip()[:8000],
                    _json(metadata),
                    now(),
                ),
            )
            self.store._audit(
                c,
                relation_id,
                "GROWTH_TRACKER_SOURCE_GUARD_ASSESSED",
                "historian_source_guard",
                assessment_id,
                actor=actor,
                payload={
                    "schema":
                        GROWTH_TRACKER_SOURCE_GUARD_SCHEMA,
                    "local_date": local_date,
                    "inventory_cutoff":
                        GROWTH_TRACKER_SOURCE_INVENTORY_CUTOFF,
                    "through_sequence":
                        effective_sequence,
                    "status": status,
                    "narrative_source_count":
                        narrative_source_count,
                    "runtime_source_count":
                        runtime_source_count,
                    "runtime_promoted_to_narrative":
                        False,
                    "source_gap_fabricated":
                        False,
                },
            )
            row = c.execute(
                """
                SELECT *
                FROM relational_growth_tracker_source_guards
                WHERE assessment_id=?
                """,
                (assessment_id,),
            ).fetchone()

        item = self._growth_tracker_source_guard_item(
            row
        )
        verification = (
            self.verify_growth_tracker_source_guard(
                assessment_id
            )
        )
        if not verification["ok"]:
            raise RuntimeError(
                GROWTH_TRACKER_SOURCE_GUARD_ERROR
                + ": source-guard readback verification failed"
            )
        item["verification"] = verification
        item["deduplicated"] = False
        return item

    def list_growth_tracker_source_guards(
        self,
        relation_id: str,
        *,
        local_date: str | None = None,
        limit: int = 200,
    ) -> list[dict[str, Any]]:
        self.store.get_relation(relation_id)
        where = ["relation_id=?"]
        args: list[Any] = [
            str(relation_id).strip()
        ]
        if local_date:
            try:
                clean_date = datetime.date.fromisoformat(
                    str(local_date).strip()
                ).isoformat()
            except ValueError as exc:
                raise ValueError(
                    GROWTH_TRACKER_SOURCE_GUARD_ERROR
                    + ": local_date must be YYYY-MM-DD"
                ) from exc
            where.append("local_date=?")
            args.append(clean_date)
        args.append(max(1, min(1000, int(limit))))
        with self.store.connect() as c:
            rows = c.execute(
                f"""
                SELECT *
                FROM relational_growth_tracker_source_guards
                WHERE {" AND ".join(where)}
                ORDER BY local_date DESC,created_at DESC
                LIMIT ?
                """,
                tuple(args),
            ).fetchall()
        return [
            self._growth_tracker_source_guard_item(row)
            for row in rows
        ]

    def verify_growth_tracker_source_guard(
        self,
        assessment_id: str,
    ) -> dict[str, Any]:
        assessment_id = str(
            assessment_id or ""
        ).strip()
        with self.store.connect() as c:
            row = c.execute(
                """
                SELECT *
                FROM relational_growth_tracker_source_guards
                WHERE assessment_id=?
                """,
                (assessment_id,),
            ).fetchone()
        if row is None:
            return {
                "ok": False,
                "schema":
                    GROWTH_TRACKER_SOURCE_GUARD_SCHEMA,
                "errors": [
                    "missing_growth_tracker_source_guard"
                ],
            }

        item = self._growth_tracker_source_guard_item(
            row
        )
        errors: list[str] = []
        (
            expected_projection,
            expected_event_ids,
            expected_narrative_count,
            expected_runtime_count,
            expected_status,
            expected_metadata,
        ) = self._growth_tracker_source_guard_projection(
            item["relation_id"],
            local_date=item["local_date"],
            through_sequence=int(
                item["through_sequence"]
            ),
        )
        expected_source_hash = (
            self._growth_tracker_source_guard_manifest_sha256(
                relation_id=item["relation_id"],
                local_date=item["local_date"],
                through_sequence=int(
                    item["through_sequence"]
                ),
                source_projection=expected_projection,
                indexed_event_ids=expected_event_ids,
            )
        )

        if (
            item["inventory_cutoff"]
            != GROWTH_TRACKER_SOURCE_INVENTORY_CUTOFF
        ):
            errors.append(
                "growth_tracker_inventory_cutoff_mismatch"
            )
        if item["source_projection"] != expected_projection:
            errors.append(
                "growth_tracker_source_projection_mismatch"
            )
        if item["indexed_event_ids"] != expected_event_ids:
            errors.append(
                "growth_tracker_indexed_event_ids_mismatch"
            )
        if (
            int(item["narrative_source_count"])
            != expected_narrative_count
        ):
            errors.append(
                "growth_tracker_narrative_source_count_mismatch"
            )
        if (
            int(item["runtime_source_count"])
            != expected_runtime_count
        ):
            errors.append(
                "growth_tracker_runtime_source_count_mismatch"
            )
        if item["status"] != expected_status:
            errors.append(
                "growth_tracker_source_guard_status_mismatch"
            )
        if (
            item["source_manifest_sha256"]
            != expected_source_hash
        ):
            errors.append(
                "growth_tracker_source_manifest_mismatch"
            )
        if item["metadata"] != expected_metadata:
            errors.append(
                "growth_tracker_source_guard_authority_mismatch"
            )

        expected_fingerprint = (
            self._growth_tracker_source_guard_fingerprint(
                source_manifest_sha256=
                    expected_source_hash,
                status=expected_status,
                metadata=expected_metadata,
            )
        )
        if (
            item["assessment_fingerprint"]
            != expected_fingerprint
        ):
            errors.append(
                "growth_tracker_source_guard_fingerprint_mismatch"
            )

        return {
            "ok": not errors,
            "schema":
                GROWTH_TRACKER_SOURCE_GUARD_SCHEMA,
            "owner": "Historian/SourceGuard",
            "assessment_id": assessment_id,
            "relation_id": item["relation_id"],
            "local_date": item["local_date"],
            "status": item["status"],
            "errors": errors,
            "authority": {
                "missing_source_fabricated": False,
                "runtime_promoted_to_narrative": False,
                "creates_evidence": False,
                "source_evidence_mutated": False,
                "historical_lane_mutated": False,
                "live_lane_mutated": False,
                "counterpart_state_mutated": False,
            },
        }

    @staticmethod
    def _historical_reconstruction_cursor_item(
        row: Any,
    ) -> dict[str, Any]:
        item = dict(row)
        item["source_candidates"] = _decode(
            item.pop("source_candidates_json"),
            [],
        )
        item["stale_source_ids"] = _decode(
            item.pop("stale_source_ids_json"),
            [],
        )
        item["metadata"] = _decode(
            item.pop("metadata_json"),
            {},
        )
        item["schema"] = (
            HISTORICAL_RECONSTRUCTION_CURSOR_SCHEMA
        )
        item["owner"] = "Historian/ReconstructionCursor"
        return item

    @staticmethod
    def _historical_reconstruction_source_candidates(
    ) -> list[dict[str, Any]]:
        return [
            dict(item)
            for item in HISTORICAL_RECONSTRUCTION_CURSOR_SOURCES
        ]

    @staticmethod
    def _historical_reconstruction_controlling_source(
        candidates: list[dict[str, Any]],
    ) -> dict[str, Any]:
        current = [
            item
            for item in candidates
            if item.get("source_state") == "CURRENT_PRIMARY"
        ]
        if len(current) != 1:
            raise RuntimeError(
                HISTORICAL_RECONSTRUCTION_CURSOR_ERROR
                + ": exactly one current primary reconstruction source is required"
            )
        return max(
            current,
            key=lambda item: int(item.get("precedence") or 0),
        )

    @staticmethod
    def _historical_reconstruction_cursor_manifest_sha256(
        *,
        relation_id: str,
        controlling_source: dict[str, Any],
        source_candidates: list[dict[str, Any]],
        stale_source_ids: list[str],
    ) -> str:
        payload = {
            "relation_id": relation_id,
            "source_cutoff":
                HISTORICAL_RECONSTRUCTION_CURSOR_SOURCE_CUTOFF,
            "controlling_source": controlling_source,
            "source_candidates": source_candidates,
            "stale_source_ids": stale_source_ids,
        }
        return hashlib.sha256(
            _json(payload).encode("utf-8")
        ).hexdigest()

    @staticmethod
    def _historical_reconstruction_cursor_fingerprint(
        *,
        source_manifest_sha256: str,
        status: str,
        metadata: dict[str, Any],
    ) -> str:
        return hashlib.sha256(
            _json(
                {
                    "source_manifest_sha256":
                        source_manifest_sha256,
                    "status": status,
                    "metadata": metadata,
                }
            ).encode("utf-8")
        ).hexdigest()

    def _historical_reconstruction_cursor_projection(
        self,
        relation_id: str,
    ) -> tuple[
        dict[str, Any],
        list[dict[str, Any]],
        list[str],
        str,
        dict[str, Any],
    ]:
        self.store.get_relation(relation_id)
        candidates = (
            self._historical_reconstruction_source_candidates()
        )
        controlling = (
            self._historical_reconstruction_controlling_source(
                candidates
            )
        )
        stale_source_ids = [
            str(item["source_id"])
            for item in candidates
            if item["source_id"]
            != controlling["source_id"]
        ]
        stale_pointer_present = any(
            item.get("source_state") == "STALE_POINTER"
            for item in candidates
        )
        superseded_cursor_present = any(
            item.get("source_state") == "SUPERSEDED_CURSOR"
            for item in candidates
        )
        status = (
            "CURRENT_CURSOR_RESOLVED_WITH_STALE_SOURCE"
            if stale_source_ids
            else "CURRENT_CURSOR_RESOLVED"
        )
        metadata = {
            "source_capability": "CAP-254",
            "source_contract_class": "EXPLICIT",
            "source_cluster":
                "07_MASTER_TEXT_INGEST historical supplement",
            "work_type": "STATE MODEL",
            "owner": "Historian/ReconstructionCursor",
            "source_cutoff":
                HISTORICAL_RECONSTRUCTION_CURSOR_SOURCE_CUTOFF,
            "stale_pointer_present":
                stale_pointer_present,
            "superseded_cursor_present":
                superseded_cursor_present,
            "current_primary_selected_explicitly": True,
            "latest_visible_is_not_future_complete": True,
            "complete_means_complete_at_supplied_source_horizon":
                True,
            "next_ingest_is_continuation_cursor": True,
            "future_hard_anchor_is_not_reconstruction_completeness":
                True,
            "later_dates_implied_complete": False,
            "offscreen_material_inferred": False,
            "missing_material_synthesized": False,
            "source_evidence_mutated": False,
            "historical_lane_mutated": False,
            "live_lane_mutated": False,
            "counterpart_state_mutated": False,
            "hidden_state_inferred": False,
            "formal_selection_inferred": False,
            "consent_inferred": False,
        }
        return (
            controlling,
            candidates,
            stale_source_ids,
            status,
            metadata,
        )

    def resolve_historical_reconstruction_cursor(
        self,
        *,
        relation_id: str,
        note: str = "",
        actor: str = "system",
    ) -> dict[str, Any]:
        relation_id = str(relation_id or "").strip()
        if not relation_id:
            raise ValueError(
                HISTORICAL_RECONSTRUCTION_CURSOR_ERROR
                + ": relation_id is required"
            )
        (
            controlling,
            candidates,
            stale_source_ids,
            status,
            metadata,
        ) = self._historical_reconstruction_cursor_projection(
            relation_id
        )
        source_manifest_sha256 = (
            self._historical_reconstruction_cursor_manifest_sha256(
                relation_id=relation_id,
                controlling_source=controlling,
                source_candidates=candidates,
                stale_source_ids=stale_source_ids,
            )
        )
        cursor_fingerprint = (
            self._historical_reconstruction_cursor_fingerprint(
                source_manifest_sha256=
                    source_manifest_sha256,
                status=status,
                metadata=metadata,
            )
        )

        with self.store.connect() as c:
            rows = c.execute(
                """
                SELECT *
                FROM relational_historical_reconstruction_cursors
                WHERE cursor_fingerprint=?
                ORDER BY created_at ASC
                """,
                (cursor_fingerprint,),
            ).fetchall()
        for row in rows:
            item = (
                self._historical_reconstruction_cursor_item(
                    row
                )
            )
            verification = (
                self.verify_historical_reconstruction_cursor(
                    item["cursor_id"]
                )
            )
            if not verification["ok"]:
                raise RuntimeError(
                    HISTORICAL_RECONSTRUCTION_CURSOR_ERROR
                    + ": existing cursor readback verification failed"
                )
            item["verification"] = verification
            item["deduplicated"] = True
            return item

        cursor_id = (
            "rel-historical-cursor-" + uuid.uuid4().hex
        )
        with self.store.connect() as c:
            c.execute(
                """
                INSERT INTO relational_historical_reconstruction_cursors(
                    cursor_id,relation_id,source_cutoff,
                    complete_through,visible_through,completeness,
                    next_ingest,controlling_source_id,
                    source_candidates_json,stale_source_ids_json,
                    source_manifest_sha256,status,cursor_fingerprint,
                    note,metadata_json,created_at
                ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                """,
                (
                    cursor_id,
                    relation_id,
                    HISTORICAL_RECONSTRUCTION_CURSOR_SOURCE_CUTOFF,
                    controlling["complete_through"],
                    controlling["visible_through"],
                    controlling["completeness"],
                    controlling["next_ingest"],
                    controlling["source_id"],
                    _json(candidates),
                    _json(stale_source_ids),
                    source_manifest_sha256,
                    status,
                    cursor_fingerprint,
                    str(note or "").strip()[:8000],
                    _json(metadata),
                    now(),
                ),
            )
            self.store._audit(
                c,
                relation_id,
                "HISTORICAL_RECONSTRUCTION_CURSOR_RESOLVED",
                "historian_reconstruction_cursor",
                cursor_id,
                actor=actor,
                payload={
                    "schema":
                        HISTORICAL_RECONSTRUCTION_CURSOR_SCHEMA,
                    "source_cutoff":
                        HISTORICAL_RECONSTRUCTION_CURSOR_SOURCE_CUTOFF,
                    "complete_through":
                        controlling["complete_through"],
                    "visible_through":
                        controlling["visible_through"],
                    "completeness":
                        controlling["completeness"],
                    "next_ingest":
                        controlling["next_ingest"],
                    "controlling_source_id":
                        controlling["source_id"],
                    "stale_source_ids":
                        stale_source_ids,
                    "later_dates_implied_complete":
                        False,
                },
            )
            row = c.execute(
                """
                SELECT *
                FROM relational_historical_reconstruction_cursors
                WHERE cursor_id=?
                """,
                (cursor_id,),
            ).fetchone()

        item = self._historical_reconstruction_cursor_item(
            row
        )
        verification = (
            self.verify_historical_reconstruction_cursor(
                cursor_id
            )
        )
        if not verification["ok"]:
            raise RuntimeError(
                HISTORICAL_RECONSTRUCTION_CURSOR_ERROR
                + ": cursor readback verification failed"
            )
        item["verification"] = verification
        item["deduplicated"] = False
        return item

    def list_historical_reconstruction_cursors(
        self,
        relation_id: str,
        *,
        limit: int = 200,
    ) -> list[dict[str, Any]]:
        self.store.get_relation(relation_id)
        with self.store.connect() as c:
            rows = c.execute(
                """
                SELECT *
                FROM relational_historical_reconstruction_cursors
                WHERE relation_id=?
                ORDER BY created_at DESC
                LIMIT ?
                """,
                (
                    str(relation_id).strip(),
                    max(1, min(1000, int(limit))),
                ),
            ).fetchall()
        return [
            self._historical_reconstruction_cursor_item(
                row
            )
            for row in rows
        ]

    def verify_historical_reconstruction_cursor(
        self,
        cursor_id: str,
    ) -> dict[str, Any]:
        cursor_id = str(cursor_id or "").strip()
        with self.store.connect() as c:
            row = c.execute(
                """
                SELECT *
                FROM relational_historical_reconstruction_cursors
                WHERE cursor_id=?
                """,
                (cursor_id,),
            ).fetchone()
        if row is None:
            return {
                "ok": False,
                "schema":
                    HISTORICAL_RECONSTRUCTION_CURSOR_SCHEMA,
                "errors": [
                    "missing_historical_reconstruction_cursor"
                ],
            }

        item = (
            self._historical_reconstruction_cursor_item(
                row
            )
        )
        errors: list[str] = []
        (
            expected_controlling,
            expected_candidates,
            expected_stale_ids,
            expected_status,
            expected_metadata,
        ) = self._historical_reconstruction_cursor_projection(
            item["relation_id"]
        )
        expected_source_hash = (
            self._historical_reconstruction_cursor_manifest_sha256(
                relation_id=item["relation_id"],
                controlling_source=expected_controlling,
                source_candidates=expected_candidates,
                stale_source_ids=expected_stale_ids,
            )
        )

        expected_fields = {
            "source_cutoff":
                HISTORICAL_RECONSTRUCTION_CURSOR_SOURCE_CUTOFF,
            "complete_through":
                expected_controlling["complete_through"],
            "visible_through":
                expected_controlling["visible_through"],
            "completeness":
                expected_controlling["completeness"],
            "next_ingest":
                expected_controlling["next_ingest"],
            "controlling_source_id":
                expected_controlling["source_id"],
            "status": expected_status,
        }
        for field, expected in expected_fields.items():
            if item.get(field) != expected:
                errors.append(
                    "historical_reconstruction_cursor_"
                    + field
                    + "_mismatch"
                )
        if (
            item["source_candidates"]
            != expected_candidates
        ):
            errors.append(
                "historical_reconstruction_source_candidates_mismatch"
            )
        if (
            item["stale_source_ids"]
            != expected_stale_ids
        ):
            errors.append(
                "historical_reconstruction_stale_sources_mismatch"
            )
        if item["metadata"] != expected_metadata:
            errors.append(
                "historical_reconstruction_cursor_authority_mismatch"
            )
        if (
            item["source_manifest_sha256"]
            != expected_source_hash
        ):
            errors.append(
                "historical_reconstruction_source_manifest_mismatch"
            )

        expected_fingerprint = (
            self._historical_reconstruction_cursor_fingerprint(
                source_manifest_sha256=
                    expected_source_hash,
                status=expected_status,
                metadata=expected_metadata,
            )
        )
        if (
            item["cursor_fingerprint"]
            != expected_fingerprint
        ):
            errors.append(
                "historical_reconstruction_cursor_fingerprint_mismatch"
            )

        return {
            "ok": not errors,
            "schema":
                HISTORICAL_RECONSTRUCTION_CURSOR_SCHEMA,
            "owner": "Historian/ReconstructionCursor",
            "cursor_id": cursor_id,
            "relation_id": item["relation_id"],
            "complete_through":
                item["complete_through"],
            "visible_through":
                item["visible_through"],
            "completeness":
                item["completeness"],
            "next_ingest":
                item["next_ingest"],
            "status": item["status"],
            "errors": errors,
            "authority": {
                "later_dates_implied_complete": False,
                "offscreen_material_inferred": False,
                "missing_material_synthesized": False,
                "source_evidence_mutated": False,
                "historical_lane_mutated": False,
                "live_lane_mutated": False,
            },
        }

    def query_patterns(
        self,
        relation_id: str,
        *,
        context_regime: str | None = None,
        domain: str | None = None,
        episode_ids: list[str] | None = None,
        limit: int = 200,
        runtime_eligible_only: bool = False,
    ) -> dict[str, Any]:
        self.store.get_relation(relation_id)
        events, actions, annotation_rows = self._episode_rows(
            relation_id,
            runtime_eligible_only=runtime_eligible_only,
        )
        annotations = {
            row["episode_id"]: self._annotation(row)
            for row in annotation_rows
        }
        requested_episode_ids = {
            str(value or "").strip()
            for value in (episode_ids or [])
            if str(value or "").strip()
        }
        actions_by_event: dict[str, list[dict[str, Any]]] = defaultdict(list)
        for row in actions:
            item = dict(row)
            item["metadata"] = _decode(item.pop("metadata_json"), {})
            actions_by_event[str(row["event_id"])].append(item)

        episodes: dict[str, dict[str, Any]] = {}
        for row in events:
            episode_id = str(row["episode_id"] or row["event_id"])
            item = episodes.setdefault(
                episode_id,
                {
                    "episode_id": episode_id,
                    "events": [],
                    "source_anchors": set(),
                    "channels": set(),
                    "modalities": set(),
                    "domains": set(),
                    "source_context_regimes": set(),
                    "annotation": annotations.get(episode_id),
                },
            )
            item["events"].append(row)
            item["source_anchors"].add(
                (
                    str(row["source_kind"]),
                    str(row["source_ref"]),
                    str(row["source_revision_id"]),
                    str(row["evidence_unit_id"]),
                )
            )
            if row["channel"]:
                item["channels"].add(str(row["channel"]))
            item["modalities"].add(str(row["modality"]))
            event_metadata = _decode(row["metadata_json"], {})
            if isinstance(event_metadata, dict):
                source_regime = str(
                    event_metadata.get("context_regime") or ""
                ).strip().lower()
                if source_regime:
                    item["source_context_regimes"].add(source_regime)
            for action in actions_by_event.get(str(row["event_id"]), []):
                item["domains"].add(str(action.get("domain") or "").lower())

        selected = []
        for episode in episodes.values():
            if (
                requested_episode_ids
                and episode["episode_id"]
                not in requested_episode_ids
            ):
                continue
            annotation = episode["annotation"]
            source_regimes = sorted(
                episode["source_context_regimes"]
            )
            episode_regime = str(
                (annotation or {}).get("context_regime")
                or (source_regimes[0] if len(source_regimes) == 1 else "")
                or "unknown"
            ).lower()
            explicit_domains = set((annotation or {}).get("domains") or [])
            effective_domains = set(episode["domains"]) | explicit_domains
            if context_regime and episode_regime != str(context_regime).lower():
                continue
            if domain and str(domain).lower() not in effective_domains:
                continue
            selected.append(
                {
                    "episode_id": episode["episode_id"],
                    "event_count": len(episode["events"]),
                    "source_anchor_count": len(episode["source_anchors"]),
                    "source_anchors": [
                        {
                            "source_kind": anchor[0],
                            "source_ref": anchor[1],
                            "source_revision_id": anchor[2],
                            "evidence_unit_id": anchor[3],
                        }
                        for anchor in sorted(episode["source_anchors"])
                    ],
                    "channels": sorted(episode["channels"]),
                    "modalities": sorted(episode["modalities"]),
                    "domains": sorted(effective_domains),
                    "context_regime": episode_regime,
                    "source_context_regimes": source_regimes,
                    "control_role": str(
                        (annotation or {}).get("control_role") or "unknown"
                    ),
                    "independence_key": str(
                        (annotation or {}).get("independence_key")
                        or episode["episode_id"]
                    ),
                    "sampling_frame": (annotation or {}).get("sampling_frame"),
                    "coverage": self._coverage_summary(episode["events"]),
                    "first_event_time": str(episode["events"][0]["event_time"]),
                    "last_event_time": str(episode["events"][-1]["event_time"]),
                }
            )

        selected.sort(key=lambda item: item["last_event_time"], reverse=True)
        selected = selected[: max(1, min(1000, int(limit)))]

        independence_groups: dict[str, list[str]] = defaultdict(list)
        channel_counts: Counter[str] = Counter()
        modality_counts: Counter[str] = Counter()
        for item in selected:
            independence_groups[item["independence_key"]].append(item["episode_id"])
            for channel in item["channels"]:
                channel_counts[channel] += 1
            for modality in item["modalities"]:
                modality_counts[modality] += 1

        total_episodes = len(selected)
        top_channel_share = (
            max(channel_counts.values()) / total_episodes
            if total_episodes and channel_counts
            else 0.0
        )
        top_modality_share = (
            max(modality_counts.values()) / total_episodes
            if total_episodes and modality_counts
            else 0.0
        )
        controls = [
            item for item in selected
            if item["control_role"] in {"negative_control", "neutral_control"}
        ]
        contradictions = [
            item for item in selected
            if item["control_role"] == "contradictory"
        ]

        return {
            "ok": True,
            "schema": "MSC-RELATIONAL-HISTORIAN-1.0",
            "relation_id": relation_id,
            "query": {
                "context_regime": context_regime,
                "domain": domain,
                "episode_ids": (
                    sorted(requested_episode_ids)
                    if requested_episode_ids
                    else None
                ),
                "runtime_eligible_only": bool(runtime_eligible_only),
            },
            "episodes": selected,
            "summary": {
                "episode_count": total_episodes,
                "independent_anchor_count": len(independence_groups),
                "negative_or_neutral_control_count": len(controls),
                "contradictory_example_count": len(contradictions),
            },
            "independence": {
                "groups": {
                    key: sorted(value)
                    for key, value in sorted(independence_groups.items())
                },
                "one_group_maximum_evidentiary_unit": True,
                "multiple_turns_in_burst_are_not_longitudinal_anchors": True,
                "shared_ancestry_does_not_multiply_weight": True,
            },
            "controls": controls,
            "contradictions": contradictions,
            "sampling_bias": {
                "channel_episode_counts": dict(channel_counts),
                "modality_episode_counts": dict(modality_counts),
                "top_channel_share": top_channel_share,
                "top_modality_share": top_modality_share,
                "channel_concentration_warning": top_channel_share >= 0.80,
                "modality_concentration_warning": top_modality_share >= 0.80,
                "absence_is_not_inactivity": True,
            },
            "authority": {
                "creates_evidence": False,
                "hidden_state_oracle": False,
                "same_event_post_state_allowed": False,
                "historical_prior_is_current_fact": False,
                "runtime_eligible_filter_applied": bool(
                    runtime_eligible_only
                ),
            },
        }
