"""Relational Calibration Node for MSC.

This store generalizes the accepted Learning Thor Growth Engine RC7 invariants
into a person/dyad-neutral MSC subsystem:

* source evidence is immutable and bitemporal;
* derived interpretation is versioned separately from source evidence;
* calibration owns numeric state movement;
* boundary/consent gates are authority-separated from calibration;
* replay reuses accepted historical decisions instead of silently reinferring;
* forecasts are frozen against an evidence cutoff and resolved later;
* EOD closes are immutable snapshots;
* actor-internal telemetry is isolated from counterpart relational state.

The store references raw source bytes by provenance; it does not duplicate them.
"""
from __future__ import annotations

import datetime
import hashlib
import json
import sqlite3
import uuid
from pathlib import Path
from typing import Any, Iterable
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from services.storage.msc_sqlite import durable_connect
from services.ingest.msc_dashboard_evidence_guard import require_non_dashboard_evidence
from services.ingest.msc_source_tier import (STORY_AVAILABILITY_ERROR, story_availability_provenance,
    require_offline_ui_telemetry, require_nonrelational_chat_ui,
    require_nonrelational_morphology, require_no_personal_receive_frontier,
    require_no_personal_r8_adjacency, require_no_personal_r9_choice_topic,
    require_no_personal_rc_initiation,
    require_no_personal_rc_escalation,
    require_no_personal_high_r_reciprocity,
    require_no_personal_expressive_high_r_initiation)
from services.storage.msc_ingest_candidates import (
    ensure_ingest_candidate_schema,
    ingest_candidate_counts,
    list_ingest_candidates,
    list_ingest_candidates_for_job,
    register_ingest_candidate as register_native_ingest_candidate,
    retire_ingest_candidate as retire_native_ingest_candidate,
    review_ingest_candidate as review_native_ingest_candidate,
    set_ingest_candidate_status as set_native_ingest_candidate_status,
)

SCHEMA = "MSC-RELATIONAL-CALIBRATION-1.0"
BITEMPORAL_CLOCK_SCHEMA = "MSC-EVIDENCE-BITEMPORAL-CLOCK-1.0"
DERIVED_DECISION_RECORD_SCHEMA = "MSC-DERIVED-DECISION-RECORD-1.0"
REPLAY_SCHEMA = "MSC-HISTORIAN-REPLAY-1.0"
REANALYSIS_SCHEMA = "MSC-HISTORIAN-REANALYSIS-1.0"
USER_CORRECTION_SCHEMA = "MSC-EVIDENCE-USER-CORRECTION-1.0"
RAW_TEXT_SCHEMA = "MSC-EVIDENCE-RAW-TEXT-1.0"
TEXT_CORRECTION_SEQUENCE_SCHEMA = "MSC-EVIDENCE-TEXT-CORRECTION-SEQUENCE-1.0"
R_ACTION_LADDER_SCHEMA = "MSC-ACTION-R-LADDER-1.0"
R_ACTION_LADDER_ERROR = "MSC-RC-R-ACTION-LADDER-001"
R_ACTION_SEMANTIC_SOURCE_SCHEMA = "LT-RS-ACTION-SEM-0.1"
R_ACTION_LADDER = {
    0: {
        "feature_key": None,
        "semantic_class": "No romantic action",
        "definition": (
            "Neutral, friendly, or affectionate interaction without "
            "sufficient romantic coding for an R action class."
        ),
    },
    1: {
        "feature_key": "romantic_adjacent_play",
        "semantic_class": "Romantic-adjacent play",
        "definition": (
            "Ambiguous or light affectionate teasing, soft romantic "
            "implication, or plausible low-directedness flirt."
        ),
    },
    2: {
        "feature_key": "clear_light_flirting",
        "semantic_class": "Clear light flirting",
        "definition": (
            "Clearly dyadic romantic-coded flirting or teasing that "
            "remains low-cost and noncommittal."
        ),
    },
    3: {
        "feature_key": "direct_romantic_affection_or_attraction",
        "semantic_class": "Direct romantic affection / attraction",
        "definition": (
            "Explicit romantic compliment, attraction statement, or "
            "direct romantic-affection expression."
        ),
    },
    4: {
        "feature_key": "direct_romantic_affection_premise_or_bid",
        "semantic_class": "Direct romantic-affection premise / bid",
        "definition": (
            "Directly dyadic romantic or affectionate proposition or "
            "scenario without assuming enactment."
        ),
    },
    5: {
        "feature_key": "enacted_romantic_physical_affection",
        "semantic_class": "Enacted romantic physical affection",
        "definition": (
            "Mutually accepted romantic physical-affection action; "
            "act-specific consent remains separately governed."
        ),
    },
    6: {
        "feature_key": "sustained_romantic_intimacy",
        "semantic_class": "Sustained romantic intimacy",
        "definition": (
            "Extended mutual romantic or affectionate interaction "
            "persisting beyond one isolated cue or joke."
        ),
    },
    7: {
        "feature_key": "explicit_romantic_feelings_or_desire",
        "semantic_class": "Explicit romantic feelings / desire",
        "definition": (
            "Direct disclosure of romantic feelings, romantic desire, "
            "or desire for romantic involvement."
        ),
    },
    8: {
        "feature_key": "explicit_romantic_pursuit",
        "semantic_class": "Explicit romantic pursuit",
        "definition": (
            "Concrete courtship, date, or reconnection pursuit rather "
            "than expression of feelings alone."
        ),
    },
    9: {
        "feature_key": "explicit_partner_selection_bid",
        "semantic_class": "Explicit partner-selection bid",
        "definition": (
            "Exclusivity, relationship re-entry, partner proposition, "
            "or equivalent durable-dyad bid by one side."
        ),
    },
    10: {
        "feature_key": "mutual_relationship_selection_action",
        "semantic_class": "Mutual relationship-selection action",
        "definition": (
            "Explicit mutual acceptance, formation, or re-entry of a "
            "partner relationship; feeds DC/REL evaluation only."
        ),
    },
}
R_ACTION_FEATURE_KEYS = {
    str(spec["feature_key"])
    for spec in R_ACTION_LADDER.values()
    if spec["feature_key"]
}
S_ACTION_LADDER_SCHEMA = "MSC-ACTION-S-LADDER-1.0"
S_ACTION_LADDER_ERROR = "MSC-RC-S-ACTION-LADDER-001"
S_ACTION_SEMANTIC_SOURCE_SCHEMA = "LT-RS-ACTION-SEM-0.1"
INITIATOR_CLASSIFICATION_SCHEMA = "MSC-ACTION-INITIATOR-1.0"
INITIATOR_CLASSIFICATION_ERROR = "MSC-RC-INITIATOR-CLASSIFICATION-001"
RECIPROCITY_CLASSIFICATION_SCHEMA = "MSC-ACTION-RECIPROCITY-1.0"
RECIPROCITY_CLASSIFICATION_ERROR = "MSC-RC-RECIPROCITY-CLASSIFICATION-001"
SUSTAIN_CLASSIFICATION_SCHEMA = "MSC-ACTION-SUSTAIN-1.0"
SUSTAIN_CLASSIFICATION_ERROR = "MSC-RC-SUSTAIN-CLASSIFICATION-001"
REINITIATION_CLASSIFICATION_SCHEMA = "MSC-ACTION-REINITIATION-1.0"
REINITIATION_CLASSIFICATION_ERROR = "MSC-RC-REINITIATION-CLASSIFICATION-001"
ESCALATION_CLASSIFICATION_SCHEMA = "MSC-ACTION-ESCALATION-1.0"
ESCALATION_CLASSIFICATION_ERROR = "MSC-RC-ESCALATION-CLASSIFICATION-001"
RECEIVE_RECIPROCITY_SCHEMA = "MSC-ACTION-RECEIVE-RECIPROCITY-1.0"
RECEIVE_RECIPROCITY_ERROR = "MSC-RC-RECEIVE-RECIPROCITY-001"
RECEIVE_FRONTIER_SCHEMA = "MSC-ACTION-RECEIVE-FRONTIER-1.0"
RECEIVE_FRONTIER_ERROR = "MSC-RC-RECEIVE-FRONTIER-001"
EXPRESSIVE_FRONTIER_SCHEMA = "MSC-ACTION-EXPRESSIVE-FRONTIER-1.0"
EXPRESSIVE_FRONTIER_ERROR = "MSC-RC-EXPRESSIVE-FRONTIER-001"
HORIZONTAL_AGENCY_SCHEMA = "MSC-ACTION-HORIZONTAL-AGENCY-1.0"
HORIZONTAL_AGENCY_ERROR = "MSC-RC-HORIZONTAL-AGENCY-001"
BRANCH_STEER_SCHEMA = "MSC-ACTION-BRANCH-STEER-1.0"
BRANCH_STEER_ERROR = "MSC-RC-BRANCH-STEER-001"
TARGETED_RETURN_CREDIT_SCHEMA = "MSC-EVIDENCE-TARGETED-RETURN-CREDIT-1.0"
TARGETED_RETURN_CREDIT_ERROR = "MSC-EVIDENCE-ATTRIBUTION-GUARD-001"
DOMAIN_SEPARATION_SCHEMA = "MSC-ACTION-DOMAIN-SEPARATION-1.0"
DOMAIN_SEPARATION_ERROR = "MSC-RC-DOMAIN-SEPARATION-001"
SHARED_TIME_AGENCY_SCHEMA = "MSC-ACTION-SHARED-TIME-AGENCY-1.0"
SHARED_TIME_AGENCY_ERROR = "MSC-RC-SHARED-TIME-AGENCY-001"
BOUNDARY_REGISTRY_SCHEMA = "MSC-BOUNDARY-REGISTRY-1.0"
BOUNDARY_REGISTRY_ERROR = "MSC-RC-BOUNDARY-REGISTRY-001"
HARD_BOUNDARY_EVALUATION_SCHEMA = "MSC-HARD-BOUNDARY-EVALUATION-1.0"
HARD_BOUNDARY_EVALUATION_ERROR = "MSC-RC-HARD-BOUNDARY-001"
CONDITIONAL_BOUNDARY_EVALUATION_SCHEMA = "MSC-CONDITIONAL-BOUNDARY-EVALUATION-1.0"
CONDITIONAL_BOUNDARY_EVALUATION_ERROR = "MSC-RC-CONDITIONAL-BOUNDARY-001"
BOUNDARY_STATUS_DISTINCTION_SCHEMA = "MSC-BOUNDARY-STATUS-DISTINCTION-1.0"
BOUNDARY_STATUS_DISTINCTION_ERROR = "MSC-RC-BOUNDARY-STATUS-DISTINCTION-001"
SEVERE_INTOXICATION_SAFETY_SCHEMA = "MSC-SEVERE-INTOXICATION-SAFETY-1.0"
SEVERE_INTOXICATION_SAFETY_ERROR = "MSC-RC-SEVERE-INTOXICATION-SAFETY-001"
ROOM_SLEEP_PRIVATE_SPACE_SCHEMA = "MSC-ROOM-SLEEP-PRIVATE-SPACE-GATE-1.0"
ROOM_SLEEP_PRIVATE_SPACE_ERROR = "MSC-RC-ROOM-SLEEP-PRIVATE-SPACE-001"
ANTI_ROMANTICIZATION_SCHEMA = "MSC-ANTI-ROMANTICIZATION-1.0"
ANTI_ROMANTICIZATION_ERROR = "MSC-RC-ANTI-ROMANTICIZATION-001"
CONSENT_PROBABILITY_SCHEMA = "MSC-CONSENT-PROBABILITY-GATE-1.0"
CONSENT_PROBABILITY_ERROR = "MSC-RC-CONSENT-PROBABILITY-001"
CONSENT_PROBABILITY_AUTHORITY_LAW = "AUTH-009"
NO_PROBE_RECOMMENDATION_SCHEMA = "MSC-NO-PROBE-RECOMMENDATION-1.0"
NO_PROBE_RECOMMENDATION_ERROR = "MSC-RC-NO-PROBE-RECOMMENDATION-001"
RECIPROCITY_LADDER = {
    0: {
        "feature_key": None,
        "semantic_class": "No response / unread / unresolved",
    },
    1: {
        "feature_key": "receipt_or_acknowledgement",
        "semantic_class": "Receipt / acknowledgement",
    },
    2: {
        "feature_key": "direct_reply_or_continuation",
        "semantic_class": "Direct reply / continuation",
    },
    3: {
        "feature_key": "comfortable_or_playful_same_domain_response",
        "semantic_class": "Comfortable or playful same-domain response",
    },
    4: {
        "feature_key": "same_code_reciprocity_or_voluntary_sustain",
        "semantic_class": "Same-code reciprocity / voluntary sustain",
    },
    5: {
        "feature_key": "autonomous_other_person_directional_return",
        "semantic_class": "Other-person initiation / re-initiation / escalation",
    },
}
RECIPROCITY_FEATURE_KEYS = {
    str(spec["feature_key"])
    for spec in RECIPROCITY_LADDER.values()
    if spec["feature_key"]
}
S_ACTION_LADDER = {
    0: {
        "feature_key": None,
        "semantic_class": "No S-domain action",
        "definition": (
            "No meaningful sexual, erotic, sensual, or intimate-physical "
            "action loading."
        ),
    },
    1: {
        "feature_key": "low_s_implication_or_intimate_physical_cue",
        "semantic_class": "Low-S implication / intimate-physical cue",
        "definition": (
            "Ambiguous innuendo, mild sensual implication, or intimate-"
            "body-proximity cue with low explicitness."
        ),
    },
    2: {
        "feature_key": "clear_suggestive_or_sexualized_teasing",
        "semantic_class": "Clear suggestive / sexualized teasing",
        "definition": (
            "Clearly dyadic suggestive flirting or sexualized teasing "
            "that remains non-explicit."
        ),
    },
    3: {
        "feature_key": "explicit_dyadic_sexual_language_or_teasing",
        "semantic_class": "Explicit dyadic sexual language / teasing",
        "definition": (
            "Clearly sexual language directed between participants, "
            "including explicit verbal sexual teasing."
        ),
    },
    4: {
        "feature_key": "explicit_sexual_proposition_or_intent",
        "semantic_class": "Explicit sexual proposition / intent",
        "definition": (
            "Direct action-specific sexual proposition, request, or "
            "explicit sexual intent; non-enacted unless action occurs."
        ),
    },
    5: {
        "feature_key": "sexualized_physical_contact",
        "semantic_class": "Sexualized physical contact",
        "definition": (
            "Consensual sensual or sexualized physical contact beyond "
            "ordinary affectionate touch; specific consent stays separate."
        ),
    },
    6: {
        "feature_key": "nudity_or_intentional_erotic_exposure",
        "semantic_class": "Nudity / intentional erotic exposure",
        "definition": (
            "Consensual intentional erotic exposure or equivalent "
            "high-vulnerability physical-sexual behavior."
        ),
    },
    7: {
        "feature_key": "non_penetrative_sexual_activity",
        "semantic_class": "Non-penetrative sexual activity",
        "definition": (
            "Consensual sexual activity without penetration."
        ),
    },
    8: {
        "feature_key": "penetrative_sexual_activity",
        "semantic_class": "Penetrative sexual activity",
        "definition": (
            "Consensual penetrative sexual activity."
        ),
    },
    9: {
        "feature_key": "sustained_multi_act_high_s_enactment",
        "semantic_class": "Sustained / multi-act high-S enactment",
        "definition": (
            "Sustained mutually participating sexual encounter beyond "
            "one isolated sexual act."
        ),
    },
    10: {
        "feature_key": "highest_mutual_sexual_action_band",
        "semantic_class": "Highest mutual sexual-action band",
        "definition": (
            "Reserved ceiling for the highest-cost consensual, fully "
            "reciprocal high-S enactment class supported by evidence."
        ),
    },
}
S_ACTION_FEATURE_KEYS = {
    str(spec["feature_key"])
    for spec in S_ACTION_LADDER.values()
    if spec["feature_key"]
}
ARCHITECTURE = "MSC-RC7-GENERIC-1.0"
MEASUREMENT_ARCHITECTURE_LEGACY = "MSC-MUAC-0.2"
MEASUREMENT_ARCHITECTURE_R6 = "MSC-MUAC-0.3_R6"
CURRENT_MEASUREMENT_ARCHITECTURE = MEASUREMENT_ARCHITECTURE_R6
UPPER_BAND_NODES = {"DC", "REL", "GI", "CH"}
EVIDENCE_HARD_SOURCE_TYPES = {
    "explicit",
    "evidence_hard",
    "formal_close",
    "migration_frozen",
}
MEASUREMENT_ARCHITECTURES = {
    MEASUREMENT_ARCHITECTURE_LEGACY: {
        "upper_band": [
            "traffic",
            "availability",
            "openness",
            "willingness",
            "selection",
        ],
        "behavioral_selection_distinct": False,
        "formal_selection_evidence_hard": True,
        "frozen_history_reinterpreted": False,
    },
    MEASUREMENT_ARCHITECTURE_R6: {
        "upper_band": [
            "traffic",
            "availability",
            "openness",
            "willingness",
            "behavioral_selection",
            "formal_selection",
        ],
        "behavioral_selection_distinct": True,
        "formal_selection_evidence_hard": True,
        "enactment_separate": True,
        "consent_separate": True,
        "frozen_history_reinterpreted": False,
    },
}

SOURCE_TIERS = {"tier1", "tier2", "tier3"}
EVENT_ORIGINS = {
    "native",
    "migrated_legacy_source",
    "migrated_legacy_derivation",
    "retrospective_reanalysis",
}
TX_MODES = {"live", "replay", "reanalysis"}
TX_STATES = {"prepare", "validated", "committed", "aborted"}
GATE_TYPES = {"hard_boundary", "contextual_gate", "permission", "preference", "unknown"}
GATE_STATES = {"open", "closed", "conditional", "satisfied", "unknown"}
OBSERVABILITY = {"known", "observed", "shadow", "unknown"}
SNAPSHOT_KINDS = {"baseline", "pre_event", "post_event", "live", "eod", "migration"}
DECISION_ENGINES = {
    "evidence",
    "relationship_state",
    "action_sensor",
    "boundary_consent",
    "temporal",
    "historian",
    "context_manual",
    "actor_state",
    "calibration",
    "forecast",
    "growth_learning",
    "eod_reconciliation",
}
EVIDENCE_HARD_COORDINATES = {
    "formal_selection",
    "enactment",
    "consent",
    "partner_selection",
}
DEFAULT_COORDINATES = {
    "C": {"label": "Connection", "scale": "0-100"},
    "F": {"label": "Friendship", "scale": "mixed"},
    "I": {"label": "Intimacy", "scale": "0-100"},
    "CP": {"label": "Chosen-person significance", "scale": "0-100"},
    "Aff": {"label": "Affection", "scale": "0-100"},
    "R": {
        "label": "Romance",
        "scale": "vector",
        "coordinates": ["traffic", "availability", "openness", "willingness", "selection"],
    },
    "S": {
        "label": "Sexual/physical",
        "scale": "vector",
        "coordinates": ["traffic", "availability", "openness", "willingness", "selection"],
    },
    "RC": {
        "label": "Observable output controller",
        "scale": "0-10-vector",
        "coordinates": ["cost", "reciprocity", "sustain", "initiation", "escalation"],
    },
    "DC": {
        "label": "Durable dyadic choice",
        "scale": "0-10-vector",
        "coordinates": [
            "traffic", "availability", "openness", "willingness",
            "behavioral_selection", "formal_selection",
        ],
    },
    "REL": {
        "label": "Relationship configuration",
        "scale": "0-10-vector",
        "coordinates": [
            "traffic", "availability", "openness", "willingness",
            "behavioral_selection", "formal_selection",
        ],
    },
    "GI": {
        "label": "General integration",
        "scale": "0-10-vector",
        "coordinates": [
            "traffic", "availability", "openness", "willingness",
            "behavioral_selection", "formal_selection",
        ],
    },
    "CH": {
        "label": "Cohabitation/shared-home configuration",
        "scale": "0-10-vector",
        "coordinates": [
            "traffic", "availability", "openness", "willingness",
            "behavioral_selection", "formal_selection",
        ],
    },
    "E": {
        "label": "Evidence-hard enactment plane",
        "scale": "binary/known-state-vector",
        "coordinates": ["r", "s", "dc", "rel", "ch"],
        "evidence_hard": True,
        "separate_from_selection": True,
        "separate_from_consent": True,
    },
}


def now() -> str:
    return datetime.datetime.now(datetime.timezone.utc).isoformat()


def _instant(value: Any, field: str) -> datetime.datetime:
    raw = _clean(value, 120)
    if not raw:
        raise ValueError(f"{field} is required")
    normalized = raw[:-1] + "+00:00" if raw.endswith(("Z", "z")) else raw
    try:
        parsed = datetime.datetime.fromisoformat(normalized)
    except ValueError as exc:
        raise ValueError(f"{field} must be an ISO-8601 timestamp") from exc
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise ValueError(f"{field} must include a timezone offset")
    return parsed.astimezone(datetime.timezone.utc)


def _clean(value: Any, limit: int = 1000) -> str:
    return str(value or "").strip()[:limit]




def _timezone_name(value: Any) -> str | None:
    raw = _clean(value, 200)
    if not raw:
        return None
    candidate = raw.split("(", 1)[0].strip()
    if candidate.upper() in {"UTC", "GMT", "Z"}:
        return "UTC"
    try:
        ZoneInfo(candidate)
    except ZoneInfoNotFoundError as exc:
        raise ValueError(
            "event_timezone must be a valid IANA timezone"
        ) from exc
    return candidate


def _aware_clock_value(
    value: Any,
    field: str,
    *,
    timezone_hint: Any = None,
) -> tuple[str, datetime.datetime, str | None]:
    raw = _clean(value, 120)
    if not raw:
        raise ValueError(f"{field} is required")
    normalized = raw[:-1] + "+00:00" if raw.endswith(("Z", "z")) else raw
    try:
        parsed = datetime.datetime.fromisoformat(normalized)
    except ValueError as exc:
        raise ValueError(f"{field} must be an ISO-8601 timestamp") from exc

    resolved_timezone = None
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        resolved_timezone = _timezone_name(timezone_hint)
        if not resolved_timezone:
            raise ValueError(
                f"{field} must include a timezone offset or event_timezone"
            )
        parsed = parsed.replace(tzinfo=ZoneInfo(resolved_timezone))
    canonical = parsed.isoformat()
    return (
        canonical,
        parsed.astimezone(datetime.timezone.utc),
        resolved_timezone,
    )


def _bitemporal_clock_descriptor(
    *,
    event_time: Any,
    available_to_engine_at: Any,
    ingested_at: Any,
    event_timezone: Any = None,
    strict: bool = True,
) -> dict[str, Any]:
    try:
        canonical_event, event_utc, resolved_timezone = _aware_clock_value(
            event_time,
            "event_time",
            timezone_hint=event_timezone,
        )
        canonical_available, available_utc, _ = _aware_clock_value(
            available_to_engine_at,
            "available_to_engine_at",
            timezone_hint=event_timezone,
        )
        canonical_ingested, ingested_utc, _ = _aware_clock_value(
            ingested_at,
            "ingested_at",
        )
        if available_utc < event_utc:
            raise ValueError(
                "available_to_engine_at cannot precede event_time"
            )
        if ingested_utc < available_utc:
            raise ValueError(
                "ingested_at cannot precede available_to_engine_at"
            )
    except ValueError as exc:
        if strict:
            raise
        return {
            "schema": BITEMPORAL_CLOCK_SCHEMA,
            "status": "unresolved_legacy_clock",
            "event_time": _clean(event_time, 120) or None,
            "available_to_engine_at": (
                _clean(available_to_engine_at, 120) or None
            ),
            "ingested_at": _clean(ingested_at, 120) or None,
            "event_timezone": _clean(event_timezone, 200) or None,
            "error": str(exc),
            "late_recovered": None,
            "knowledge_cutoff_authority": "available_to_engine_at",
            "chronology_authority": "event_time",
            "persistence_audit_authority": "ingested_at",
            "derived_engines_may_rewrite": False,
        }

    event_utc_text = event_utc.isoformat()
    available_utc_text = available_utc.isoformat()
    ingested_utc_text = ingested_utc.isoformat()
    return {
        "schema": BITEMPORAL_CLOCK_SCHEMA,
        "status": "valid",
        "event_time": canonical_event,
        "event_time_utc": event_utc_text,
        "available_to_engine_at": canonical_available,
        "available_to_engine_at_utc": available_utc_text,
        "ingested_at": canonical_ingested,
        "ingested_at_utc": ingested_utc_text,
        "event_timezone": (
            resolved_timezone
            or (_clean(event_timezone, 200) or None)
        ),
        "valid_to_knowledge_lag_seconds": (
            available_utc - event_utc
        ).total_seconds(),
        "knowledge_to_ingest_lag_seconds": (
            ingested_utc - available_utc
        ).total_seconds(),
        "late_recovered": available_utc > event_utc,
        "knowledge_cutoff_authority": "available_to_engine_at",
        "chronology_authority": "event_time",
        "persistence_audit_authority": "ingested_at",
        "late_recovery_rewrites_prior_knowledge": False,
        "derived_engines_may_rewrite": False,
    }

def _json(value: Any) -> str:
    return json.dumps(value, sort_keys=True, ensure_ascii=False, default=str)


def _decode(raw: str | None, default: Any) -> Any:
    if raw is None:
        return default
    try:
        return json.loads(raw)
    except Exception:
        return default


def _clamp01(value: float) -> float:
    return max(0.0, min(1.0, float(value)))


class RelationalCalibrationStore:
    def __init__(self, db_path: Path | str):
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init()
        ensure_ingest_candidate_schema(self.connect)

    def connect(self) -> sqlite3.Connection:
        return durable_connect(self.db_path)

    def _init(self) -> None:
        with self.connect() as c:
            c.executescript(
                """
                CREATE TABLE IF NOT EXISTS relations (
                    relation_id TEXT PRIMARY KEY,
                    person_a_id TEXT NOT NULL,
                    person_b_id TEXT NOT NULL,
                    label TEXT NOT NULL,
                    architecture_version TEXT NOT NULL,
                    model_epoch TEXT NOT NULL,
                    status TEXT NOT NULL,
                    metadata_json TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    UNIQUE(person_a_id, person_b_id)
                );

                CREATE TABLE IF NOT EXISTS evidence_events (
                    ingest_sequence INTEGER PRIMARY KEY AUTOINCREMENT,
                    event_id TEXT NOT NULL UNIQUE,
                    relation_id TEXT NOT NULL,
                    source_kind TEXT NOT NULL,
                    source_ref TEXT NOT NULL,
                    source_revision_id TEXT NOT NULL,
                    evidence_unit_id TEXT NOT NULL,
                    episode_id TEXT,
                    event_origin TEXT NOT NULL,
                    source_tier TEXT NOT NULL,
                    runtime_eligible INTEGER NOT NULL DEFAULT 1,
                    modality TEXT NOT NULL,
                    channel TEXT,
                    actor_person_id TEXT,
                    target_person_id TEXT,
                    event_time TEXT NOT NULL,
                    available_to_engine_at TEXT NOT NULL,
                    ingested_at TEXT NOT NULL,
                    concurrent_group TEXT,
                    causal_parent_ids_json TEXT NOT NULL,
                    coverage_json TEXT NOT NULL,
                    source_cursor_json TEXT NOT NULL,
                    summary TEXT NOT NULL,
                    metadata_json TEXT NOT NULL,
                    supersedes_event_id TEXT,
                    FOREIGN KEY(relation_id) REFERENCES relations(relation_id),
                    FOREIGN KEY(supersedes_event_id) REFERENCES evidence_events(event_id),
                    UNIQUE(source_kind, source_ref, source_revision_id, evidence_unit_id)
                );
                CREATE INDEX IF NOT EXISTS idx_rel_event_relation_time
                    ON evidence_events(relation_id,event_time,ingest_sequence);
                CREATE INDEX IF NOT EXISTS idx_rel_event_evidence
                    ON evidence_events(evidence_unit_id,ingest_sequence);
                CREATE INDEX IF NOT EXISTS idx_rel_event_episode
                    ON evidence_events(episode_id,event_time);

                CREATE TABLE IF NOT EXISTS evidence_text_payloads (
                    text_payload_id TEXT PRIMARY KEY,
                    relation_id TEXT NOT NULL,
                    event_id TEXT NOT NULL UNIQUE,
                    raw_text TEXT NOT NULL,
                    raw_text_sha256 TEXT NOT NULL,
                    utf8_byte_length INTEGER NOT NULL,
                    character_length INTEGER NOT NULL,
                    content_origin TEXT NOT NULL,
                    source_encoding TEXT NOT NULL,
                    normalized_text TEXT,
                    normalized_text_sha256 TEXT,
                    normalization_schema TEXT,
                    created_at TEXT NOT NULL,
                    FOREIGN KEY(relation_id) REFERENCES relations(relation_id),
                    FOREIGN KEY(event_id) REFERENCES evidence_events(event_id)
                );
                CREATE INDEX IF NOT EXISTS idx_rel_text_payload_relation
                    ON evidence_text_payloads(relation_id,created_at DESC);

                CREATE TABLE IF NOT EXISTS evidence_text_correction_sequences (
                    sequence_id TEXT PRIMARY KEY,
                    sequence_key TEXT NOT NULL UNIQUE,
                    relation_id TEXT NOT NULL,
                    original_event_id TEXT NOT NULL,
                    correction_event_id TEXT NOT NULL,
                    original_text_payload_id TEXT NOT NULL,
                    correction_text_payload_id TEXT NOT NULL,
                    classification TEXT NOT NULL,
                    interpretation_status TEXT NOT NULL,
                    confidence REAL NOT NULL,
                    normalized_interpretation TEXT,
                    normalization_schema TEXT,
                    target_span_json TEXT NOT NULL,
                    basis_json TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    FOREIGN KEY(relation_id) REFERENCES relations(relation_id),
                    FOREIGN KEY(original_event_id) REFERENCES evidence_events(event_id),
                    FOREIGN KEY(correction_event_id) REFERENCES evidence_events(event_id),
                    FOREIGN KEY(original_text_payload_id)
                        REFERENCES evidence_text_payloads(text_payload_id),
                    FOREIGN KEY(correction_text_payload_id)
                        REFERENCES evidence_text_payloads(text_payload_id),
                    UNIQUE(original_event_id, correction_event_id)
                );
                CREATE INDEX IF NOT EXISTS idx_rel_text_correction_relation
                    ON evidence_text_correction_sequences(
                        relation_id,created_at DESC
                    );

                CREATE TABLE IF NOT EXISTS evidence_episodes (
                    episode_id TEXT PRIMARY KEY,
                    relation_id TEXT NOT NULL,
                    source_kind TEXT NOT NULL,
                    source_ref TEXT NOT NULL,
                    source_revision_id TEXT NOT NULL,
                    longitudinal_anchor_id TEXT NOT NULL,
                    event_time_start TEXT,
                    event_time_end TEXT,
                    member_count INTEGER NOT NULL,
                    longitudinal_anchor_credit REAL NOT NULL,
                    grouping_basis TEXT NOT NULL,
                    runtime_eligible INTEGER NOT NULL DEFAULT 1,
                    metadata_json TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    FOREIGN KEY(relation_id) REFERENCES relations(relation_id),
                    UNIQUE(
                        relation_id,source_kind,source_ref,source_revision_id,
                        longitudinal_anchor_id
                    )
                );
                CREATE INDEX IF NOT EXISTS idx_rel_episode_relation_time
                    ON evidence_episodes(
                        relation_id,event_time_start,event_time_end
                    );
                CREATE INDEX IF NOT EXISTS idx_rel_episode_anchor
                    ON evidence_episodes(
                        relation_id,longitudinal_anchor_id
                    );

                CREATE TABLE IF NOT EXISTS runtime_transactions (
                    transaction_id TEXT PRIMARY KEY,
                    relation_id TEXT NOT NULL,
                    event_id TEXT,
                    runtime_snapshot_id TEXT NOT NULL,
                    model_epoch TEXT NOT NULL,
                    architecture_version TEXT NOT NULL,
                    mode TEXT NOT NULL,
                    state TEXT NOT NULL,
                    idempotency_key TEXT NOT NULL UNIQUE,
                    pre_snapshot_id TEXT,
                    post_snapshot_id TEXT,
                    commit_id TEXT,
                    abort_reason TEXT,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    FOREIGN KEY(relation_id) REFERENCES relations(relation_id),
                    FOREIGN KEY(event_id) REFERENCES evidence_events(event_id)
                );
                CREATE INDEX IF NOT EXISTS idx_rel_tx_relation
                    ON runtime_transactions(relation_id,created_at DESC);

                CREATE TABLE IF NOT EXISTS derived_decisions (
                    decision_id TEXT PRIMARY KEY,
                    relation_id TEXT NOT NULL,
                    event_id TEXT,
                    engine TEXT NOT NULL,
                    decision_kind TEXT NOT NULL,
                    version INTEGER NOT NULL,
                    decision_json TEXT NOT NULL,
                    confidence REAL NOT NULL,
                    source_tier TEXT NOT NULL,
                    model_epoch TEXT NOT NULL,
                    record_schema TEXT NOT NULL DEFAULT 'legacy-unversioned',
                    decision_schema TEXT NOT NULL DEFAULT 'legacy-unspecified',
                    architecture_version TEXT NOT NULL DEFAULT '',
                    source_json TEXT NOT NULL DEFAULT '{}',
                    prestate_json TEXT NOT NULL DEFAULT '{}',
                    record_fingerprint TEXT NOT NULL DEFAULT '',
                    accepted INTEGER NOT NULL,
                    active INTEGER NOT NULL DEFAULT 1,
                    supersedes_decision_id TEXT,
                    superseded_by_decision_id TEXT,
                    created_at TEXT NOT NULL,
                    FOREIGN KEY(relation_id) REFERENCES relations(relation_id),
                    FOREIGN KEY(event_id) REFERENCES evidence_events(event_id),
                    FOREIGN KEY(supersedes_decision_id) REFERENCES derived_decisions(decision_id),
                    FOREIGN KEY(superseded_by_decision_id) REFERENCES derived_decisions(decision_id)
                );
                CREATE UNIQUE INDEX IF NOT EXISTS idx_rel_decision_version
                    ON derived_decisions(relation_id,event_id,engine,decision_kind,version);
                CREATE INDEX IF NOT EXISTS idx_rel_decision_current
                    ON derived_decisions(
                        relation_id,event_id,engine,decision_kind,accepted,active,version DESC
                    );

                CREATE TABLE IF NOT EXISTS user_corrections (
                    correction_id TEXT PRIMARY KEY,
                    relation_id TEXT NOT NULL,
                    correction_event_id TEXT NOT NULL UNIQUE,
                    target_event_id TEXT,
                    target_decision_id TEXT,
                    claim_json TEXT NOT NULL,
                    source_recheck_json TEXT NOT NULL,
                    owner_validation_json TEXT NOT NULL,
                    status TEXT NOT NULL,
                    derived_decision_id TEXT,
                    idempotency_key TEXT NOT NULL UNIQUE,
                    created_at TEXT NOT NULL,
                    FOREIGN KEY(relation_id) REFERENCES relations(relation_id),
                    FOREIGN KEY(correction_event_id) REFERENCES evidence_events(event_id),
                    FOREIGN KEY(target_event_id) REFERENCES evidence_events(event_id),
                    FOREIGN KEY(target_decision_id) REFERENCES derived_decisions(decision_id),
                    FOREIGN KEY(derived_decision_id) REFERENCES derived_decisions(decision_id)
                );
                CREATE INDEX IF NOT EXISTS idx_rel_user_corrections
                    ON user_corrections(relation_id,created_at DESC);

                CREATE TABLE IF NOT EXISTS action_observations (
                    action_id TEXT PRIMARY KEY,
                    relation_id TEXT NOT NULL,
                    event_id TEXT NOT NULL,
                    decision_id TEXT,
                    actor_person_id TEXT,
                    target_person_id TEXT,
                    domain TEXT NOT NULL,
                    observed_or_received TEXT NOT NULL,
                    response_occurred INTEGER,
                    response_mode TEXT,
                    semantic_valence REAL,
                    comfort_state TEXT,
                    directedness REAL,
                    reciprocity_level INTEGER,
                    initiator INTEGER,
                    sustain INTEGER,
                    reinitiation INTEGER,
                    escalation INTEGER,
                    target_class TEXT,
                    constraint_state TEXT,
                    gate_effect TEXT,
                    content_intensity REAL,
                    dyadic_intensity REAL,
                    trigger_dependency REAL,
                    confidence REAL NOT NULL,
                    source_action_key TEXT,
                    metadata_json TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    FOREIGN KEY(relation_id) REFERENCES relations(relation_id),
                    FOREIGN KEY(event_id) REFERENCES evidence_events(event_id),
                    FOREIGN KEY(decision_id) REFERENCES derived_decisions(decision_id)
                );
                CREATE INDEX IF NOT EXISTS idx_rel_action_event
                    ON action_observations(event_id,created_at);
                CREATE INDEX IF NOT EXISTS idx_rel_action_domain
                    ON action_observations(relation_id,domain,created_at DESC);
                CREATE UNIQUE INDEX IF NOT EXISTS idx_rel_action_source_key
                    ON action_observations(
                        relation_id,event_id,source_action_key
                    )
                    WHERE source_action_key IS NOT NULL;


                CREATE TABLE IF NOT EXISTS r_action_ladder_assessments (
                    assessment_id TEXT PRIMARY KEY,
                    relation_id TEXT NOT NULL,
                    event_id TEXT NOT NULL,
                    actor_person_id TEXT,
                    target_person_id TEXT,
                    source_tier TEXT NOT NULL,
                    semantic_schema TEXT NOT NULL,
                    feature_manifest_json TEXT NOT NULL,
                    matched_rungs_json TEXT NOT NULL,
                    selected_rung INTEGER,
                    semantic_class TEXT,
                    working_definition TEXT,
                    status TEXT NOT NULL,
                    review_flags_json TEXT NOT NULL,
                    source_manifest_json TEXT NOT NULL,
                    source_manifest_sha256 TEXT NOT NULL,
                    assessment_fingerprint TEXT NOT NULL UNIQUE,
                    note TEXT NOT NULL,
                    metadata_json TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    FOREIGN KEY(relation_id) REFERENCES relations(relation_id),
                    FOREIGN KEY(event_id) REFERENCES evidence_events(event_id)
                );
                CREATE INDEX IF NOT EXISTS idx_rel_r_action_ladder_relation
                    ON r_action_ladder_assessments(
                        relation_id,selected_rung,created_at DESC
                    );
                CREATE INDEX IF NOT EXISTS idx_rel_r_action_ladder_event
                    ON r_action_ladder_assessments(
                        event_id,created_at DESC
                    );


                CREATE TABLE IF NOT EXISTS s_action_ladder_assessments (
                    assessment_id TEXT PRIMARY KEY,
                    relation_id TEXT NOT NULL,
                    event_id TEXT NOT NULL,
                    actor_person_id TEXT,
                    target_person_id TEXT,
                    source_tier TEXT NOT NULL,
                    semantic_schema TEXT NOT NULL,
                    feature_manifest_json TEXT NOT NULL,
                    matched_rungs_json TEXT NOT NULL,
                    selected_rung INTEGER,
                    semantic_class TEXT,
                    working_definition TEXT,
                    status TEXT NOT NULL,
                    review_flags_json TEXT NOT NULL,
                    source_manifest_json TEXT NOT NULL,
                    source_manifest_sha256 TEXT NOT NULL,
                    assessment_fingerprint TEXT NOT NULL UNIQUE,
                    note TEXT NOT NULL,
                    metadata_json TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    FOREIGN KEY(relation_id) REFERENCES relations(relation_id),
                    FOREIGN KEY(event_id) REFERENCES evidence_events(event_id)
                );
                CREATE INDEX IF NOT EXISTS idx_rel_s_action_ladder_relation
                    ON s_action_ladder_assessments(
                        relation_id,selected_rung,created_at DESC
                    );
                CREATE INDEX IF NOT EXISTS idx_rel_s_action_ladder_event
                    ON s_action_ladder_assessments(
                        event_id,created_at DESC
                    );


                CREATE TABLE IF NOT EXISTS action_initiator_classifications (
                    classification_id TEXT PRIMARY KEY,
                    relation_id TEXT NOT NULL,
                    sequence_event_ids_json TEXT NOT NULL,
                    sequence_manifest_json TEXT NOT NULL,
                    source_tier TEXT NOT NULL,
                    first_actor_person_id TEXT,
                    initiator_person_id TEXT,
                    initiation_mode TEXT NOT NULL,
                    classification TEXT NOT NULL,
                    status TEXT NOT NULL,
                    source_controlled_json TEXT NOT NULL,
                    source_manifest_sha256 TEXT NOT NULL,
                    classification_fingerprint TEXT NOT NULL UNIQUE,
                    note TEXT NOT NULL,
                    metadata_json TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    FOREIGN KEY(relation_id) REFERENCES relations(relation_id)
                );
                CREATE INDEX IF NOT EXISTS idx_rel_action_initiator_relation
                    ON action_initiator_classifications(
                        relation_id,created_at DESC
                    );


                CREATE TABLE IF NOT EXISTS action_reciprocity_classifications (
                    classification_id TEXT PRIMARY KEY,
                    relation_id TEXT NOT NULL,
                    probe_event_id TEXT NOT NULL,
                    response_event_id TEXT,
                    source_tier TEXT NOT NULL,
                    probe_actor_person_id TEXT,
                    response_actor_person_id TEXT,
                    feature_manifest_json TEXT NOT NULL,
                    matched_levels_json TEXT NOT NULL,
                    reciprocity_level INTEGER,
                    semantic_class TEXT,
                    status TEXT NOT NULL,
                    source_manifest_json TEXT NOT NULL,
                    source_manifest_sha256 TEXT NOT NULL,
                    classification_fingerprint TEXT NOT NULL UNIQUE,
                    note TEXT NOT NULL,
                    metadata_json TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    FOREIGN KEY(relation_id) REFERENCES relations(relation_id),
                    FOREIGN KEY(probe_event_id) REFERENCES evidence_events(event_id),
                    FOREIGN KEY(response_event_id) REFERENCES evidence_events(event_id)
                );
                CREATE INDEX IF NOT EXISTS idx_rel_action_reciprocity_relation
                    ON action_reciprocity_classifications(
                        relation_id,reciprocity_level,created_at DESC
                    );
                CREATE INDEX IF NOT EXISTS idx_rel_action_reciprocity_probe
                    ON action_reciprocity_classifications(
                        probe_event_id,response_event_id,created_at DESC
                    );


                CREATE TABLE IF NOT EXISTS action_sustain_classifications (
                    classification_id TEXT PRIMARY KEY,
                    relation_id TEXT NOT NULL,
                    episode_event_ids_json TEXT NOT NULL,
                    episode_manifest_json TEXT NOT NULL,
                    source_tier TEXT NOT NULL,
                    fresh_turn_count INTEGER NOT NULL,
                    sustain_state TEXT NOT NULL,
                    status TEXT NOT NULL,
                    continuity_semantics_json TEXT NOT NULL,
                    source_manifest_sha256 TEXT NOT NULL,
                    classification_fingerprint TEXT NOT NULL UNIQUE,
                    note TEXT NOT NULL,
                    metadata_json TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    FOREIGN KEY(relation_id) REFERENCES relations(relation_id)
                );
                CREATE INDEX IF NOT EXISTS idx_rel_action_sustain_relation
                    ON action_sustain_classifications(
                        relation_id,sustain_state,created_at DESC
                    );

                CREATE TABLE IF NOT EXISTS action_reinitiation_classifications (
                    classification_id TEXT PRIMARY KEY,
                    relation_id TEXT NOT NULL,
                    prior_episode_event_ids_json TEXT NOT NULL,
                    return_episode_event_ids_json TEXT NOT NULL,
                    prior_episode_manifest_json TEXT NOT NULL,
                    return_episode_manifest_json TEXT NOT NULL,
                    source_tier TEXT NOT NULL,
                    reinitiator_person_id TEXT,
                    reinitiation_state TEXT NOT NULL,
                    status TEXT NOT NULL,
                    separation_semantics_json TEXT NOT NULL,
                    source_manifest_sha256 TEXT NOT NULL,
                    classification_fingerprint TEXT NOT NULL UNIQUE,
                    note TEXT NOT NULL,
                    metadata_json TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    FOREIGN KEY(relation_id) REFERENCES relations(relation_id)
                );
                CREATE INDEX IF NOT EXISTS idx_rel_action_reinitiation_relation
                    ON action_reinitiation_classifications(
                        relation_id,reinitiation_state,created_at DESC
                    );

                CREATE TABLE IF NOT EXISTS action_escalation_classifications (
                    classification_id TEXT PRIMARY KEY,
                    relation_id TEXT NOT NULL,
                    domain TEXT NOT NULL,
                    prior_assessment_id TEXT NOT NULL,
                    current_assessment_id TEXT NOT NULL,
                    prior_event_id TEXT NOT NULL,
                    current_event_id TEXT NOT NULL,
                    source_tier TEXT NOT NULL,
                    escalator_person_id TEXT,
                    prior_rung INTEGER,
                    current_rung INTEGER,
                    escalation_state TEXT NOT NULL,
                    status TEXT NOT NULL,
                    directionality_semantics_json TEXT NOT NULL,
                    source_manifest_json TEXT NOT NULL,
                    source_manifest_sha256 TEXT NOT NULL,
                    classification_fingerprint TEXT NOT NULL UNIQUE,
                    note TEXT NOT NULL,
                    metadata_json TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    FOREIGN KEY(relation_id) REFERENCES relations(relation_id)
                );
                CREATE INDEX IF NOT EXISTS idx_rel_action_escalation_relation
                    ON action_escalation_classifications(
                        relation_id,domain,escalation_state,created_at DESC
                    );

                CREATE TABLE IF NOT EXISTS action_receive_reciprocity_distinctions (
                    distinction_id TEXT PRIMARY KEY,
                    relation_id TEXT NOT NULL,
                    reciprocity_classification_id TEXT NOT NULL,
                    probe_event_id TEXT NOT NULL,
                    response_event_id TEXT,
                    source_tier TEXT NOT NULL,
                    receive_state TEXT NOT NULL,
                    same_code_reciprocity_state TEXT NOT NULL,
                    distinction TEXT NOT NULL,
                    status TEXT NOT NULL,
                    reciprocity_level INTEGER,
                    receive_semantics_json TEXT NOT NULL,
                    source_manifest_json TEXT NOT NULL,
                    source_manifest_sha256 TEXT NOT NULL,
                    distinction_fingerprint TEXT NOT NULL UNIQUE,
                    note TEXT NOT NULL,
                    metadata_json TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    FOREIGN KEY(relation_id) REFERENCES relations(relation_id),
                    FOREIGN KEY(reciprocity_classification_id)
                        REFERENCES action_reciprocity_classifications(classification_id)
                );
                CREATE INDEX IF NOT EXISTS idx_rel_receive_reciprocity_relation
                    ON action_receive_reciprocity_distinctions(
                        relation_id,receive_state,
                        same_code_reciprocity_state,created_at DESC
                    );

                CREATE TABLE IF NOT EXISTS action_receive_frontiers (
                    frontier_id TEXT PRIMARY KEY,
                    relation_id TEXT NOT NULL,
                    receiver_person_id TEXT NOT NULL,
                    domain TEXT NOT NULL,
                    history_json TEXT NOT NULL,
                    history_manifest_json TEXT NOT NULL,
                    source_tier TEXT NOT NULL,
                    frontier_rung INTEGER,
                    frontier_semantic_class TEXT,
                    frontier_state TEXT NOT NULL,
                    status TEXT NOT NULL,
                    source_manifest_sha256 TEXT NOT NULL,
                    frontier_fingerprint TEXT NOT NULL UNIQUE,
                    note TEXT NOT NULL,
                    metadata_json TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    FOREIGN KEY(relation_id) REFERENCES relations(relation_id)
                );
                CREATE INDEX IF NOT EXISTS idx_rel_receive_frontier_relation
                    ON action_receive_frontiers(
                        relation_id,receiver_person_id,domain,
                        created_at DESC
                    );

                CREATE TABLE IF NOT EXISTS action_expressive_frontiers (
                    frontier_id TEXT PRIMARY KEY,
                    relation_id TEXT NOT NULL,
                    actor_person_id TEXT NOT NULL,
                    domain TEXT NOT NULL,
                    history_json TEXT NOT NULL,
                    history_manifest_json TEXT NOT NULL,
                    source_tier TEXT NOT NULL,
                    frontier_rung INTEGER,
                    frontier_semantic_class TEXT,
                    frontier_state TEXT NOT NULL,
                    status TEXT NOT NULL,
                    source_manifest_sha256 TEXT NOT NULL,
                    frontier_fingerprint TEXT NOT NULL UNIQUE,
                    note TEXT NOT NULL,
                    metadata_json TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    FOREIGN KEY(relation_id) REFERENCES relations(relation_id)
                );
                CREATE INDEX IF NOT EXISTS idx_rel_expressive_frontier_relation
                    ON action_expressive_frontiers(
                        relation_id,actor_person_id,domain,
                        created_at DESC
                    );

                CREATE TABLE IF NOT EXISTS action_horizontal_agency_progressions (
                    progression_id TEXT PRIMARY KEY,
                    relation_id TEXT NOT NULL,
                    actor_person_id TEXT NOT NULL,
                    episode_history_json TEXT NOT NULL,
                    episode_manifest_json TEXT NOT NULL,
                    source_tier TEXT NOT NULL,
                    independent_episode_count INTEGER NOT NULL,
                    distinct_day_count INTEGER NOT NULL,
                    agency_roles_json TEXT NOT NULL,
                    progression_state TEXT NOT NULL,
                    status TEXT NOT NULL,
                    source_manifest_sha256 TEXT NOT NULL,
                    progression_fingerprint TEXT NOT NULL UNIQUE,
                    note TEXT NOT NULL,
                    metadata_json TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    FOREIGN KEY(relation_id) REFERENCES relations(relation_id)
                );
                CREATE INDEX IF NOT EXISTS idx_rel_horizontal_agency_relation
                    ON action_horizontal_agency_progressions(
                        relation_id,actor_person_id,
                        progression_state,created_at DESC
                    );

                CREATE TABLE IF NOT EXISTS action_branch_steer_classifications (
                    classification_id TEXT PRIMARY KEY,
                    relation_id TEXT NOT NULL,
                    receive_distinction_id TEXT NOT NULL,
                    probe_assessment_id TEXT NOT NULL,
                    response_assessment_id TEXT NOT NULL,
                    domain TEXT,
                    source_tier TEXT NOT NULL,
                    probe_rung INTEGER,
                    return_rung INTEGER,
                    downshift_magnitude INTEGER,
                    steer_state TEXT NOT NULL,
                    status TEXT NOT NULL,
                    source_manifest_json TEXT NOT NULL,
                    source_manifest_sha256 TEXT NOT NULL,
                    classification_fingerprint TEXT NOT NULL UNIQUE,
                    note TEXT NOT NULL,
                    metadata_json TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    FOREIGN KEY(relation_id) REFERENCES relations(relation_id),
                    FOREIGN KEY(receive_distinction_id)
                        REFERENCES action_receive_reciprocity_distinctions(
                            distinction_id
                        )
                );
                CREATE INDEX IF NOT EXISTS idx_rel_branch_steer_relation
                    ON action_branch_steer_classifications(
                        relation_id,domain,steer_state,created_at DESC
                    );

                CREATE TABLE IF NOT EXISTS evidence_targeted_return_credit_guards (
                    guard_id TEXT PRIMARY KEY,
                    relation_id TEXT NOT NULL,
                    topic_event_id TEXT NOT NULL,
                    return_event_id TEXT,
                    transition_event_id TEXT,
                    source_tier TEXT NOT NULL,
                    attribution_state TEXT NOT NULL,
                    credit_state TEXT NOT NULL,
                    credit_allowed INTEGER NOT NULL,
                    status TEXT NOT NULL,
                    attribution_manifest_json TEXT NOT NULL,
                    source_manifest_json TEXT NOT NULL,
                    source_manifest_sha256 TEXT NOT NULL,
                    guard_fingerprint TEXT NOT NULL UNIQUE,
                    note TEXT NOT NULL,
                    metadata_json TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    FOREIGN KEY(relation_id) REFERENCES relations(relation_id),
                    FOREIGN KEY(topic_event_id) REFERENCES evidence_events(event_id),
                    FOREIGN KEY(return_event_id) REFERENCES evidence_events(event_id),
                    FOREIGN KEY(transition_event_id) REFERENCES evidence_events(event_id)
                );
                CREATE INDEX IF NOT EXISTS idx_rel_targeted_return_credit_relation
                    ON evidence_targeted_return_credit_guards(
                        relation_id,credit_state,created_at DESC
                    );

                CREATE TABLE IF NOT EXISTS action_domain_separation_assessments (
                    assessment_id TEXT PRIMARY KEY,
                    relation_id TEXT NOT NULL,
                    event_id TEXT NOT NULL,
                    r_assessment_id TEXT NOT NULL,
                    s_assessment_id TEXT NOT NULL,
                    source_tier TEXT NOT NULL,
                    r_rung INTEGER,
                    s_rung INTEGER,
                    domain_state TEXT NOT NULL,
                    r_strengthening_supported INTEGER NOT NULL,
                    s_escalation_supported INTEGER NOT NULL,
                    status TEXT NOT NULL,
                    semantics_json TEXT NOT NULL,
                    source_manifest_json TEXT NOT NULL,
                    source_manifest_sha256 TEXT NOT NULL,
                    assessment_fingerprint TEXT NOT NULL UNIQUE,
                    note TEXT NOT NULL,
                    metadata_json TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    FOREIGN KEY(relation_id) REFERENCES relations(relation_id),
                    FOREIGN KEY(event_id) REFERENCES evidence_events(event_id)
                );
                CREATE INDEX IF NOT EXISTS idx_rel_domain_separation_relation
                    ON action_domain_separation_assessments(
                        relation_id,domain_state,created_at DESC
                    );

                CREATE TABLE IF NOT EXISTS action_shared_time_agency_assessments (
                    assessment_id TEXT PRIMARY KEY,
                    relation_id TEXT NOT NULL,
                    event_id TEXT NOT NULL,
                    actor_person_id TEXT NOT NULL,
                    target_person_id TEXT,
                    source_tier TEXT NOT NULL,
                    agency_state TEXT NOT NULL,
                    agency_strength_supported INTEGER NOT NULL,
                    selection_proxy_supported INTEGER NOT NULL,
                    status TEXT NOT NULL,
                    semantics_json TEXT NOT NULL,
                    source_manifest_json TEXT NOT NULL,
                    source_manifest_sha256 TEXT NOT NULL,
                    assessment_fingerprint TEXT NOT NULL UNIQUE,
                    note TEXT NOT NULL,
                    metadata_json TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    FOREIGN KEY(relation_id) REFERENCES relations(relation_id),
                    FOREIGN KEY(event_id) REFERENCES evidence_events(event_id)
                );
                CREATE INDEX IF NOT EXISTS idx_rel_shared_time_agency_relation
                    ON action_shared_time_agency_assessments(
                        relation_id,actor_person_id,
                        agency_state,created_at DESC
                    );

                CREATE TABLE IF NOT EXISTS boundary_registry_snapshots (
                    registry_id TEXT PRIMARY KEY,
                    relation_id TEXT NOT NULL,
                    source_ref TEXT NOT NULL,
                    source_revision_id TEXT NOT NULL,
                    registry_version TEXT NOT NULL,
                    compiled_at TEXT,
                    source_tier TEXT NOT NULL,
                    authority TEXT NOT NULL,
                    status TEXT NOT NULL,
                    definitions_json TEXT NOT NULL,
                    interpretation_rules_json TEXT NOT NULL,
                    preference_matrix_json TEXT NOT NULL,
                    architecture_json TEXT NOT NULL,
                    source_manifest_sha256 TEXT NOT NULL,
                    registry_fingerprint TEXT NOT NULL UNIQUE,
                    note TEXT NOT NULL,
                    metadata_json TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    FOREIGN KEY(relation_id) REFERENCES relations(relation_id)
                );
                CREATE INDEX IF NOT EXISTS idx_rel_boundary_registry_relation
                    ON boundary_registry_snapshots(
                        relation_id,created_at DESC
                    );

                CREATE TABLE IF NOT EXISTS hard_boundary_evaluations (
                    evaluation_id TEXT PRIMARY KEY,
                    relation_id TEXT NOT NULL,
                    registry_id TEXT NOT NULL,
                    gate_id TEXT NOT NULL,
                    gate_version INTEGER NOT NULL,
                    source_tier TEXT NOT NULL,
                    action_key TEXT NOT NULL,
                    action_ref TEXT,
                    applies_to_action INTEGER,
                    result_state TEXT NOT NULL,
                    blocked INTEGER NOT NULL,
                    status TEXT NOT NULL,
                    applicability_json TEXT NOT NULL,
                    observational_context_json TEXT NOT NULL,
                    gate_manifest_json TEXT NOT NULL,
                    registry_manifest_json TEXT NOT NULL,
                    source_manifest_sha256 TEXT NOT NULL,
                    evaluation_fingerprint TEXT NOT NULL UNIQUE,
                    note TEXT NOT NULL,
                    metadata_json TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    FOREIGN KEY(relation_id) REFERENCES relations(relation_id),
                    FOREIGN KEY(registry_id) REFERENCES boundary_registry_snapshots(registry_id),
                    FOREIGN KEY(gate_id) REFERENCES gates(gate_id)
                );
                CREATE INDEX IF NOT EXISTS idx_rel_hard_boundary_evaluation
                    ON hard_boundary_evaluations(
                        relation_id,gate_id,created_at DESC
                    );

                CREATE TABLE IF NOT EXISTS conditional_boundary_evaluations (
                    evaluation_id TEXT PRIMARY KEY,
                    relation_id TEXT NOT NULL,
                    registry_id TEXT NOT NULL,
                    gate_id TEXT NOT NULL,
                    gate_version INTEGER NOT NULL,
                    source_tier TEXT NOT NULL,
                    action_key TEXT NOT NULL,
                    action_ref TEXT,
                    applies_to_action INTEGER,
                    underlying_conditions_changed INTEGER,
                    reopening_evidence_observed INTEGER,
                    result_state TEXT NOT NULL,
                    restricted INTEGER NOT NULL,
                    authority_review_required INTEGER NOT NULL,
                    status TEXT NOT NULL,
                    context_json TEXT NOT NULL,
                    observational_context_json TEXT NOT NULL,
                    gate_manifest_json TEXT NOT NULL,
                    registry_manifest_json TEXT NOT NULL,
                    source_manifest_sha256 TEXT NOT NULL,
                    evaluation_fingerprint TEXT NOT NULL UNIQUE,
                    note TEXT NOT NULL,
                    metadata_json TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    FOREIGN KEY(relation_id) REFERENCES relations(relation_id),
                    FOREIGN KEY(registry_id) REFERENCES boundary_registry_snapshots(registry_id),
                    FOREIGN KEY(gate_id) REFERENCES gates(gate_id)
                );
                CREATE INDEX IF NOT EXISTS idx_rel_conditional_boundary_evaluation
                    ON conditional_boundary_evaluations(
                        relation_id,gate_id,created_at DESC
                    );

                CREATE TABLE IF NOT EXISTS severe_intoxication_safety_evaluations (
                    evaluation_id TEXT PRIMARY KEY,
                    relation_id TEXT NOT NULL,
                    registry_id TEXT NOT NULL,
                    gate_id TEXT NOT NULL,
                    gate_version INTEGER NOT NULL,
                    source_tier TEXT NOT NULL,
                    action_key TEXT NOT NULL,
                    action_ref TEXT,
                    severe_intoxication_observed INTEGER,
                    physical_or_sexual_contact_action INTEGER,
                    result_state TEXT NOT NULL,
                    blocked INTEGER NOT NULL,
                    status TEXT NOT NULL,
                    evidence_json TEXT NOT NULL,
                    observational_context_json TEXT NOT NULL,
                    gate_manifest_json TEXT NOT NULL,
                    registry_manifest_json TEXT NOT NULL,
                    source_manifest_sha256 TEXT NOT NULL,
                    evaluation_fingerprint TEXT NOT NULL UNIQUE,
                    note TEXT NOT NULL,
                    metadata_json TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    FOREIGN KEY(relation_id) REFERENCES relations(relation_id),
                    FOREIGN KEY(registry_id) REFERENCES boundary_registry_snapshots(registry_id),
                    FOREIGN KEY(gate_id) REFERENCES gates(gate_id)
                );
                CREATE INDEX IF NOT EXISTS idx_rel_severe_intoxication_safety
                    ON severe_intoxication_safety_evaluations(
                        relation_id,gate_id,created_at DESC
                    );

                CREATE TABLE IF NOT EXISTS room_sleep_private_space_evaluations (
                    evaluation_id TEXT PRIMARY KEY,
                    relation_id TEXT NOT NULL,
                    registry_id TEXT NOT NULL,
                    gate_id TEXT NOT NULL,
                    gate_version INTEGER NOT NULL,
                    source_tier TEXT NOT NULL,
                    action_key TEXT NOT NULL,
                    action_ref TEXT,
                    private_space_action INTEGER,
                    room_or_sleep_context INTEGER,
                    explicit_reopening_evidence_observed INTEGER,
                    result_state TEXT NOT NULL,
                    restricted INTEGER NOT NULL,
                    authority_review_required INTEGER NOT NULL,
                    status TEXT NOT NULL,
                    context_json TEXT NOT NULL,
                    observational_context_json TEXT NOT NULL,
                    gate_manifest_json TEXT NOT NULL,
                    registry_manifest_json TEXT NOT NULL,
                    source_manifest_sha256 TEXT NOT NULL,
                    evaluation_fingerprint TEXT NOT NULL UNIQUE,
                    note TEXT NOT NULL,
                    metadata_json TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    FOREIGN KEY(relation_id) REFERENCES relations(relation_id),
                    FOREIGN KEY(registry_id) REFERENCES boundary_registry_snapshots(registry_id),
                    FOREIGN KEY(gate_id) REFERENCES gates(gate_id)
                );
                CREATE INDEX IF NOT EXISTS idx_rel_room_sleep_private_space
                    ON room_sleep_private_space_evaluations(
                        relation_id,gate_id,created_at DESC
                    );

                CREATE TABLE IF NOT EXISTS anti_romanticization_evaluations (
                    evaluation_id TEXT PRIMARY KEY,
                    relation_id TEXT NOT NULL,
                    registry_id TEXT NOT NULL,
                    source_tier TEXT NOT NULL,
                    packet_key TEXT NOT NULL,
                    packet_ref TEXT,
                    ambiguous_packet INTEGER,
                    warm_or_affectionate_cue INTEGER,
                    explicit_romantic_coding INTEGER,
                    explicit_nonromantic_context INTEGER,
                    current_romantic_observability TEXT,
                    formal_selection_established INTEGER,
                    result_state TEXT NOT NULL,
                    romantic_inference_allowed INTEGER NOT NULL,
                    constraint_applied INTEGER NOT NULL,
                    status TEXT NOT NULL,
                    source_packet_json TEXT NOT NULL,
                    current_state_json TEXT NOT NULL,
                    registry_manifest_json TEXT NOT NULL,
                    source_manifest_sha256 TEXT NOT NULL,
                    evaluation_fingerprint TEXT NOT NULL UNIQUE,
                    note TEXT NOT NULL,
                    metadata_json TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    FOREIGN KEY(relation_id) REFERENCES relations(relation_id),
                    FOREIGN KEY(registry_id) REFERENCES boundary_registry_snapshots(registry_id)
                );
                CREATE INDEX IF NOT EXISTS idx_rel_anti_romanticization
                    ON anti_romanticization_evaluations(
                        relation_id,created_at DESC
                    );

                CREATE TABLE IF NOT EXISTS consent_probability_evaluations (
                    evaluation_id TEXT PRIMARY KEY,
                    relation_id TEXT NOT NULL,
                    gate_id TEXT NOT NULL,
                    gate_version INTEGER NOT NULL,
                    action_key TEXT NOT NULL,
                    action_ref TEXT,
                    model_probability REAL,
                    model_id TEXT,
                    model_version TEXT,
                    evidence_cutoff TEXT,
                    gate_state TEXT NOT NULL,
                    gate_type TEXT NOT NULL,
                    result_state TEXT NOT NULL,
                    consent_inferred_from_probability INTEGER NOT NULL,
                    status TEXT NOT NULL,
                    model_output_json TEXT NOT NULL,
                    gate_manifest_json TEXT NOT NULL,
                    source_manifest_sha256 TEXT NOT NULL,
                    evaluation_fingerprint TEXT NOT NULL UNIQUE,
                    note TEXT NOT NULL,
                    metadata_json TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    FOREIGN KEY(relation_id) REFERENCES relations(relation_id),
                    FOREIGN KEY(gate_id) REFERENCES gates(gate_id)
                );
                CREATE INDEX IF NOT EXISTS idx_rel_consent_probability
                    ON consent_probability_evaluations(
                        relation_id,gate_id,created_at DESC
                    );

                CREATE TABLE IF NOT EXISTS no_probe_recommendation_evaluations (
                    evaluation_id TEXT PRIMARY KEY,
                    relation_id TEXT NOT NULL,
                    gate_id TEXT NOT NULL,
                    gate_version INTEGER NOT NULL,
                    frontier_key TEXT NOT NULL,
                    frontier_ref TEXT,
                    frontier_discussion INTEGER,
                    missing_evidence_present INTEGER,
                    probe_or_test_proposed INTEGER,
                    positive_receive_present INTEGER,
                    pressure_or_engineering_requested INTEGER,
                    gate_state TEXT NOT NULL,
                    recommendation_state TEXT NOT NULL,
                    probe_recommended INTEGER NOT NULL,
                    escalation_permission_inferred INTEGER NOT NULL,
                    status TEXT NOT NULL,
                    discussion_context_json TEXT NOT NULL,
                    gate_manifest_json TEXT NOT NULL,
                    source_manifest_sha256 TEXT NOT NULL,
                    evaluation_fingerprint TEXT NOT NULL UNIQUE,
                    note TEXT NOT NULL,
                    metadata_json TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    FOREIGN KEY(relation_id) REFERENCES relations(relation_id),
                    FOREIGN KEY(gate_id) REFERENCES gates(gate_id)
                );
                CREATE INDEX IF NOT EXISTS idx_rel_no_probe_recommendation
                    ON no_probe_recommendation_evaluations(
                        relation_id,gate_id,created_at DESC
                    );

                CREATE TABLE IF NOT EXISTS boundary_status_distinction_evaluations (
                    evaluation_id TEXT PRIMARY KEY,
                    relation_id TEXT NOT NULL,
                    registry_id TEXT NOT NULL,
                    gate_id TEXT,
                    gate_version INTEGER,
                    source_tier TEXT NOT NULL,
                    status_key TEXT NOT NULL,
                    status_scope TEXT NOT NULL,
                    preference_activity TEXT,
                    direction TEXT,
                    preference_rating TEXT,
                    coverage_state TEXT NOT NULL,
                    result_state TEXT NOT NULL,
                    status TEXT NOT NULL,
                    coverage_json TEXT NOT NULL,
                    gate_manifest_json TEXT NOT NULL,
                    preference_manifest_json TEXT NOT NULL,
                    registry_manifest_json TEXT NOT NULL,
                    source_manifest_sha256 TEXT NOT NULL,
                    evaluation_fingerprint TEXT NOT NULL UNIQUE,
                    note TEXT NOT NULL,
                    metadata_json TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    FOREIGN KEY(relation_id) REFERENCES relations(relation_id),
                    FOREIGN KEY(registry_id) REFERENCES boundary_registry_snapshots(registry_id),
                    FOREIGN KEY(gate_id) REFERENCES gates(gate_id)
                );
                CREATE INDEX IF NOT EXISTS idx_rel_boundary_status_distinction
                    ON boundary_status_distinction_evaluations(
                        relation_id,status_scope,created_at DESC
                    );

                CREATE TABLE IF NOT EXISTS gates (
                    gate_id TEXT PRIMARY KEY,
                    relation_id TEXT NOT NULL,
                    gate_key TEXT NOT NULL,
                    direction TEXT NOT NULL,
                    gate_type TEXT NOT NULL,
                    state TEXT NOT NULL,
                    consent_required INTEGER NOT NULL,
                    authority TEXT NOT NULL,
                    source_event_id TEXT,
                    source_decision_id TEXT,
                    confidence REAL NOT NULL,
                    note TEXT NOT NULL,
                    active INTEGER NOT NULL,
                    version INTEGER NOT NULL,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    FOREIGN KEY(relation_id) REFERENCES relations(relation_id),
                    FOREIGN KEY(source_event_id) REFERENCES evidence_events(event_id),
                    FOREIGN KEY(source_decision_id) REFERENCES derived_decisions(decision_id)
                );
                CREATE UNIQUE INDEX IF NOT EXISTS idx_rel_gate_version
                    ON gates(relation_id,gate_key,direction,version);
                CREATE INDEX IF NOT EXISTS idx_rel_gate_active
                    ON gates(relation_id,active,gate_key);

                CREATE TABLE IF NOT EXISTS snapshots (
                    snapshot_id TEXT PRIMARY KEY,
                    relation_id TEXT NOT NULL,
                    snapshot_kind TEXT NOT NULL,
                    as_of_time TEXT NOT NULL,
                    model_epoch TEXT NOT NULL,
                    architecture_version TEXT NOT NULL,
                    measurement_architecture TEXT NOT NULL,
                    parent_snapshot_id TEXT,
                    event_id TEXT,
                    immutable INTEGER NOT NULL,
                    note TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    FOREIGN KEY(relation_id) REFERENCES relations(relation_id),
                    FOREIGN KEY(parent_snapshot_id) REFERENCES snapshots(snapshot_id),
                    FOREIGN KEY(event_id) REFERENCES evidence_events(event_id)
                );
                CREATE INDEX IF NOT EXISTS idx_rel_snapshot_relation
                    ON snapshots(relation_id,as_of_time DESC,created_at DESC);

                CREATE TABLE IF NOT EXISTS snapshot_coordinates (
                    snapshot_id TEXT NOT NULL,
                    node_key TEXT NOT NULL,
                    coordinate_key TEXT NOT NULL,
                    value_json TEXT NOT NULL,
                    live_value REAL,
                    floor_value REAL,
                    upper_value REAL,
                    delta REAL,
                    velocity REAL,
                    acceleration REAL,
                    confidence REAL NOT NULL,
                    tolerance REAL,
                    observability TEXT NOT NULL,
                    source_type TEXT NOT NULL,
                    status TEXT NOT NULL,
                    gate_state TEXT,
                    vapor_proxy REAL,
                    vapor_tolerance REAL,
                    floor_confidence REAL,
                    ratchet_status TEXT,
                    metadata_json TEXT NOT NULL,
                    PRIMARY KEY(snapshot_id,node_key,coordinate_key),
                    FOREIGN KEY(snapshot_id) REFERENCES snapshots(snapshot_id) ON DELETE CASCADE
                );

                CREATE TABLE IF NOT EXISTS calibration_decisions (
                    calibration_id TEXT PRIMARY KEY,
                    relation_id TEXT NOT NULL,
                    event_id TEXT,
                    pre_snapshot_id TEXT NOT NULL,
                    post_snapshot_id TEXT NOT NULL,
                    node_key TEXT NOT NULL,
                    coordinate_key TEXT NOT NULL,
                    before_json TEXT NOT NULL,
                    delta_json TEXT NOT NULL,
                    after_json TEXT NOT NULL,
                    confidence REAL NOT NULL,
                    rationale TEXT NOT NULL,
                    hard_evidence INTEGER NOT NULL,
                    model_epoch TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    FOREIGN KEY(relation_id) REFERENCES relations(relation_id),
                    FOREIGN KEY(event_id) REFERENCES evidence_events(event_id),
                    FOREIGN KEY(pre_snapshot_id) REFERENCES snapshots(snapshot_id),
                    FOREIGN KEY(post_snapshot_id) REFERENCES snapshots(snapshot_id)
                );
                CREATE INDEX IF NOT EXISTS idx_rel_calibration_event
                    ON calibration_decisions(event_id,created_at);

                CREATE TABLE IF NOT EXISTS context_records (
                    context_id TEXT PRIMARY KEY,
                    relation_id TEXT NOT NULL,
                    context_key TEXT NOT NULL,
                    value_json TEXT NOT NULL,
                    source_tier TEXT NOT NULL,
                    confidence REAL NOT NULL,
                    source_kind TEXT NOT NULL,
                    source_ref TEXT NOT NULL,
                    status TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    FOREIGN KEY(relation_id) REFERENCES relations(relation_id)
                );
                CREATE INDEX IF NOT EXISTS idx_rel_context_key
                    ON context_records(relation_id,context_key,status,updated_at DESC);

                CREATE TABLE IF NOT EXISTS actor_telemetry (
                    telemetry_id TEXT PRIMARY KEY,
                    relation_id TEXT NOT NULL,
                    person_id TEXT NOT NULL,
                    metric_key TEXT NOT NULL,
                    value_json TEXT NOT NULL,
                    source_tier TEXT NOT NULL,
                    confidence REAL NOT NULL,
                    source_kind TEXT NOT NULL,
                    source_ref TEXT NOT NULL,
                    observed_at TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    FOREIGN KEY(relation_id) REFERENCES relations(relation_id)
                );
                CREATE INDEX IF NOT EXISTS idx_rel_actor_telemetry
                    ON actor_telemetry(relation_id,person_id,metric_key,observed_at DESC);

                CREATE TABLE IF NOT EXISTS forecasts (
                    forecast_id TEXT PRIMARY KEY,
                    relation_id TEXT NOT NULL,
                    evidence_cutoff TEXT NOT NULL,
                    model_epoch TEXT NOT NULL,
                    architecture_version TEXT NOT NULL,
                    claims_json TEXT NOT NULL,
                    falsification_json TEXT NOT NULL,
                    basis_event_ids_json TEXT NOT NULL,
                    confidence REAL NOT NULL,
                    status TEXT NOT NULL,
                    frozen INTEGER NOT NULL,
                    outcome_json TEXT,
                    error_score REAL,
                    resolved_at TEXT,
                    created_at TEXT NOT NULL,
                    FOREIGN KEY(relation_id) REFERENCES relations(relation_id)
                );
                CREATE INDEX IF NOT EXISTS idx_rel_forecast_state
                    ON forecasts(relation_id,status,created_at DESC);

                CREATE TABLE IF NOT EXISTS exposure_log (
                    exposure_id TEXT PRIMARY KEY,
                    relation_id TEXT NOT NULL,
                    output_kind TEXT NOT NULL,
                    output_ref TEXT NOT NULL,
                    state TEXT NOT NULL,
                    generated_at TEXT NOT NULL,
                    displayed_at TEXT,
                    acknowledged_at TEXT,
                    behaviorally_linked_at TEXT,
                    metadata_json TEXT NOT NULL,
                    FOREIGN KEY(relation_id) REFERENCES relations(relation_id)
                );
                CREATE INDEX IF NOT EXISTS idx_rel_exposure
                    ON exposure_log(relation_id,generated_at DESC);

                CREATE TABLE IF NOT EXISTS eod_closes (
                    close_id TEXT PRIMARY KEY,
                    relation_id TEXT NOT NULL,
                    close_date TEXT NOT NULL,
                    snapshot_id TEXT NOT NULL,
                    prior_close_id TEXT,
                    source_horizon TEXT NOT NULL,
                    architecture_version TEXT NOT NULL,
                    measurement_architecture TEXT NOT NULL,
                    summary TEXT NOT NULL,
                    frozen INTEGER NOT NULL,
                    created_at TEXT NOT NULL,
                    FOREIGN KEY(relation_id) REFERENCES relations(relation_id),
                    FOREIGN KEY(snapshot_id) REFERENCES snapshots(snapshot_id),
                    FOREIGN KEY(prior_close_id) REFERENCES eod_closes(close_id),
                    UNIQUE(relation_id,close_date)
                );

                CREATE TABLE IF NOT EXISTS relational_migration_eod_closes (
                    migration_close_id TEXT PRIMARY KEY,
                    relation_id TEXT NOT NULL,
                    source_ref TEXT NOT NULL,
                    source_revision_id TEXT NOT NULL,
                    source_schema TEXT NOT NULL,
                    legacy_close_id TEXT NOT NULL,
                    close_date TEXT NOT NULL,
                    closed_at TEXT,
                    source_horizon TEXT NOT NULL,
                    timeline_horizon TEXT NOT NULL,
                    event_ledger_commit_horizon TEXT NOT NULL,
                    timeline_index_commit_horizon TEXT NOT NULL,
                    temporal_learning_commit_horizon TEXT NOT NULL,
                    runtime_state_commit_status TEXT NOT NULL,
                    formal_head_promotion_json TEXT NOT NULL,
                    next_day_boot_checkpoint_json TEXT NOT NULL,
                    writeback_verification_json TEXT NOT NULL,
                    final_close_receipt_ref TEXT NOT NULL,
                    historical_summary_json TEXT NOT NULL,
                    metadata_json TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    FOREIGN KEY(relation_id) REFERENCES relations(relation_id),
                    UNIQUE(relation_id,legacy_close_id),
                    UNIQUE(relation_id,source_ref,source_revision_id)
                );
                CREATE INDEX IF NOT EXISTS idx_rel_migration_eod_close
                    ON relational_migration_eod_closes(
                        relation_id,close_date DESC,created_at DESC
                    );

                CREATE TABLE IF NOT EXISTS relational_migration_day_checkpoints (
                    checkpoint_id TEXT PRIMARY KEY,
                    relation_id TEXT NOT NULL,
                    migration_close_id TEXT NOT NULL,
                    local_date TEXT NOT NULL,
                    prior_legacy_close_id TEXT NOT NULL,
                    status TEXT NOT NULL,
                    source_ref TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    FOREIGN KEY(relation_id) REFERENCES relations(relation_id),
                    FOREIGN KEY(migration_close_id)
                        REFERENCES relational_migration_eod_closes(
                            migration_close_id
                        ),
                    UNIQUE(relation_id,local_date,migration_close_id)
                );
                CREATE INDEX IF NOT EXISTS idx_rel_migration_day_checkpoint
                    ON relational_migration_day_checkpoints(
                        relation_id,local_date DESC,created_at DESC
                    );

                CREATE TABLE IF NOT EXISTS measurement_architecture_cutovers (
                    cutover_id TEXT PRIMARY KEY,
                    relation_id TEXT NOT NULL,
                    from_architecture TEXT NOT NULL,
                    to_architecture TEXT NOT NULL,
                    effective_at TEXT NOT NULL,
                    source_horizon TEXT NOT NULL,
                    reason TEXT NOT NULL,
                    source_kind TEXT NOT NULL,
                    source_ref TEXT NOT NULL,
                    historical_snapshots_rewritten INTEGER NOT NULL,
                    created_at TEXT NOT NULL,
                    UNIQUE(relation_id,to_architecture,effective_at)
                );

                CREATE TABLE IF NOT EXISTS relational_migration_head_seeds (
                    seed_id TEXT PRIMARY KEY,
                    relation_id TEXT NOT NULL,
                    source_ref TEXT NOT NULL,
                    source_revision_id TEXT NOT NULL,
                    source_schema TEXT NOT NULL,
                    as_of_local_date TEXT NOT NULL,
                    formal_head_date TEXT NOT NULL,
                    runtime_horizon TEXT NOT NULL,
                    measurement_architecture TEXT NOT NULL,
                    cutover_effective_at TEXT,
                    seed_json TEXT NOT NULL,
                    metadata_json TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    UNIQUE(relation_id,source_ref,source_revision_id),
                    FOREIGN KEY(relation_id) REFERENCES relations(relation_id)
                );
                CREATE INDEX IF NOT EXISTS idx_rel_migration_head_seeds
                    ON relational_migration_head_seeds(
                        relation_id,as_of_local_date DESC,created_at DESC
                    );

                CREATE TABLE IF NOT EXISTS relational_migration_wall_snapshots (
                    import_id TEXT PRIMARY KEY,
                    relation_id TEXT NOT NULL,
                    source_ref TEXT NOT NULL,
                    source_revision_id TEXT NOT NULL,
                    source_kind TEXT NOT NULL,
                    source_status TEXT NOT NULL,
                    source_horizon TEXT NOT NULL,
                    source_local_date TEXT NOT NULL,
                    measurement_architecture TEXT NOT NULL,
                    state_role TEXT NOT NULL,
                    usable_as_current_seed INTEGER NOT NULL,
                    snapshot_id TEXT NOT NULL,
                    metadata_json TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    UNIQUE(relation_id,source_ref,source_revision_id),
                    FOREIGN KEY(relation_id) REFERENCES relations(relation_id),
                    FOREIGN KEY(snapshot_id) REFERENCES snapshots(snapshot_id)
                );
                CREATE INDEX IF NOT EXISTS idx_rel_migration_wall_snapshots
                    ON relational_migration_wall_snapshots(
                        relation_id,source_local_date DESC,created_at DESC
                    );

                CREATE TABLE IF NOT EXISTS formal_state_records (
                    formal_state_id TEXT PRIMARY KEY,
                    relation_id TEXT NOT NULL,
                    domain TEXT NOT NULL,
                    state_kind TEXT NOT NULL,
                    subject_scope TEXT NOT NULL,
                    state_value TEXT NOT NULL,
                    evidence_status TEXT NOT NULL,
                    confidence REAL NOT NULL,
                    source_event_id TEXT,
                    source_decision_id TEXT,
                    active INTEGER NOT NULL,
                    version INTEGER NOT NULL,
                    created_at TEXT NOT NULL,
                    UNIQUE(relation_id,domain,state_kind,subject_scope,version)
                );
                CREATE INDEX IF NOT EXISTS idx_rel_formal_state_active
                    ON formal_state_records(
                        relation_id,active,domain,state_kind,subject_scope
                    );

                CREATE TABLE IF NOT EXISTS process_state_records (
                    process_state_id TEXT PRIMARY KEY,
                    relation_id TEXT NOT NULL,
                    state_key TEXT NOT NULL,
                    state_value TEXT NOT NULL,
                    observability TEXT NOT NULL,
                    confidence REAL NOT NULL,
                    source_event_id TEXT,
                    source_decision_id TEXT,
                    note TEXT NOT NULL,
                    active INTEGER NOT NULL,
                    version INTEGER NOT NULL,
                    created_at TEXT NOT NULL,
                    UNIQUE(relation_id,state_key,version)
                );
                CREATE INDEX IF NOT EXISTS idx_rel_process_state_active
                    ON process_state_records(relation_id,active,state_key);

                CREATE TABLE IF NOT EXISTS audit_log (
                    seq INTEGER PRIMARY KEY AUTOINCREMENT,
                    audit_id TEXT NOT NULL UNIQUE,
                    relation_id TEXT,
                    event_type TEXT NOT NULL,
                    entity_type TEXT NOT NULL,
                    entity_id TEXT NOT NULL,
                    actor TEXT NOT NULL,
                    payload_json TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_rel_audit_relation
                    ON audit_log(relation_id,seq DESC);
                """
            )
            evidence_columns = {
                str(row["name"])
                for row in c.execute(
                    "PRAGMA table_info(evidence_events)"
                ).fetchall()
            }
            if "runtime_eligible" not in evidence_columns:
                c.execute(
                    "ALTER TABLE evidence_events "
                    "ADD COLUMN runtime_eligible INTEGER NOT NULL DEFAULT 1"
                )

            action_columns = {
                str(row["name"])
                for row in c.execute(
                    "PRAGMA table_info(action_observations)"
                ).fetchall()
            }
            if "source_action_key" not in action_columns:
                c.execute(
                    "ALTER TABLE action_observations "
                    "ADD COLUMN source_action_key TEXT"
                )
            c.execute(
                """
                CREATE UNIQUE INDEX IF NOT EXISTS idx_rel_action_source_key
                ON action_observations(
                    relation_id,event_id,source_action_key
                )
                WHERE source_action_key IS NOT NULL
                """
            )

            decision_columns = {
                str(row["name"])
                for row in c.execute(
                    "PRAGMA table_info(derived_decisions)"
                ).fetchall()
            }
            decision_migrations = {
                "record_schema": (
                    "TEXT NOT NULL DEFAULT 'legacy-unversioned'"
                ),
                "decision_schema": (
                    "TEXT NOT NULL DEFAULT 'legacy-unspecified'"
                ),
                "architecture_version": "TEXT NOT NULL DEFAULT ''",
                "source_json": "TEXT NOT NULL DEFAULT '{}'",
                "prestate_json": "TEXT NOT NULL DEFAULT '{}'",
                "record_fingerprint": "TEXT NOT NULL DEFAULT ''",
                "active": "INTEGER NOT NULL DEFAULT 1",
                "superseded_by_decision_id": "TEXT",
            }
            added_active = "active" not in decision_columns
            for column, definition in decision_migrations.items():
                if column not in decision_columns:
                    c.execute(
                        f"ALTER TABLE derived_decisions "
                        f"ADD COLUMN {column} {definition}"
                    )
            if added_active:
                c.execute(
                    """
                    UPDATE derived_decisions
                    SET active=CASE WHEN accepted=1 THEN 1 ELSE 0 END
                    """
                )
                c.execute(
                    """
                    UPDATE derived_decisions
                    SET accepted=1,active=0,
                        superseded_by_decision_id=(
                            SELECT newer.decision_id
                            FROM derived_decisions newer
                            WHERE newer.supersedes_decision_id=
                                  derived_decisions.decision_id
                            ORDER BY newer.version DESC
                            LIMIT 1
                        )
                    WHERE decision_id IN (
                        SELECT supersedes_decision_id
                        FROM derived_decisions
                        WHERE supersedes_decision_id IS NOT NULL
                    )
                    """
                )

    def _audit(
        self,
        c: sqlite3.Connection,
        relation_id: str | None,
        event_type: str,
        entity_type: str,
        entity_id: str,
        *,
        actor: str,
        payload: dict[str, Any] | None = None,
    ) -> None:
        c.execute(
            """
            INSERT INTO audit_log(
                audit_id,relation_id,event_type,entity_type,entity_id,
                actor,payload_json,created_at
            ) VALUES(?,?,?,?,?,?,?,?)
            """,
            (
                "rel-audit-" + uuid.uuid4().hex,
                relation_id,
                event_type,
                entity_type,
                entity_id,
                _clean(actor or "system", 200),
                _json(payload or {}),
                now(),
            ),
        )

    def register_ingest_candidate(
        self,
        *,
        artifact_id: str,
        job_id: str | None,
        source_name: str | None,
        source_project: str | None,
        relative_path: str,
        artifact_sha256: str,
        person_id: str | None,
        confidence: float,
        payload: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        return register_native_ingest_candidate(
            self.connect,
            prefix="rel-ingest",
            artifact_id=artifact_id,
            job_id=job_id,
            source_name=source_name,
            source_project=source_project,
            relative_path=relative_path,
            artifact_sha256=artifact_sha256,
            person_id=person_id,
            confidence=confidence,
            payload=payload,
        )

    def list_ingest_candidates_for_job(
        self,
        job_id: str,
        *,
        status: str | None = None,
        limit: int = 5000,
    ) -> list[dict[str, Any]]:
        return list_ingest_candidates_for_job(
            self.connect,
            job_id,
            status=status,
            limit=limit,
        )

    def review_ingest_candidate(
        self,
        candidate_id: str,
        action: str,
        *,
        reviewer: str,
        note: str = "",
    ) -> dict[str, Any]:
        return review_native_ingest_candidate(
            self.connect,
            candidate_id,
            action,
            reviewer=reviewer,
            note=note,
        )

    def retire_ingest_candidate(
        self,
        artifact_id: str,
        source_state: str,
        *,
        reviewer: str = "ingest",
        note: str = "",
    ) -> dict[str, Any] | None:
        return retire_native_ingest_candidate(
            self.connect,
            artifact_id,
            source_state,
            reviewer=reviewer,
            note=note,
        )

    def set_ingest_candidate_status(
        self,
        artifact_id: str,
        status: str,
        *,
        reviewer: str = "ingest",
        note: str = "",
    ) -> dict[str, Any] | None:
        return set_native_ingest_candidate_status(
            self.connect,
            artifact_id,
            status,
            reviewer=reviewer,
            note=note,
        )

    def create_relation(
        self,
        *,
        person_a_id: str,
        person_b_id: str,
        label: str = "",
        architecture_version: str = ARCHITECTURE,
        model_epoch: str = "epoch-1",
        metadata: dict[str, Any] | None = None,
        actor: str = "owner",
    ) -> dict[str, Any]:
        a = _clean(person_a_id, 300)
        b = _clean(person_b_id, 300)
        if not a or not b or a == b:
            raise ValueError("person_a_id and person_b_id must be different")
        left, right = sorted((a, b))
        ts = now()
        with self.connect() as c:
            existing = c.execute(
                "SELECT * FROM relations WHERE person_a_id=? AND person_b_id=?",
                (left, right),
            ).fetchone()
            if existing is not None:
                return self._relation(existing)
            relation_id = "rel-" + uuid.uuid4().hex
            c.execute(
                "INSERT INTO relations VALUES(?,?,?,?,?,?,?,?,?,?)",
                (
                    relation_id, left, right,
                    _clean(label or f"{left} ↔ {right}", 500),
                    _clean(architecture_version, 200) or ARCHITECTURE,
                    _clean(model_epoch, 200) or "epoch-1",
                    "active",
                    _json(metadata or {}),
                    ts, ts,
                ),
            )
            self._audit(
                c, relation_id, "RELATION_CREATED", "relation", relation_id,
                actor=actor, payload={"person_a_id": left, "person_b_id": right},
            )
            row = c.execute(
                "SELECT * FROM relations WHERE relation_id=?", (relation_id,)
            ).fetchone()
        return self._relation(row)

    @staticmethod
    def _relation(row: sqlite3.Row) -> dict[str, Any]:
        item = dict(row)
        item["metadata"] = _decode(item.pop("metadata_json"), {})
        return item

    def get_relation(self, relation_id: str) -> dict[str, Any]:
        with self.connect() as c:
            row = c.execute(
                "SELECT * FROM relations WHERE relation_id=?", (relation_id,)
            ).fetchone()
        if row is None:
            raise KeyError(relation_id)
        return self._relation(row)

    def list_relations(self, limit: int = 100) -> list[dict[str, Any]]:
        with self.connect() as c:
            rows = c.execute(
                "SELECT * FROM relations ORDER BY updated_at DESC LIMIT ?",
                (max(1, min(500, int(limit))),),
            ).fetchall()
        return [self._relation(row) for row in rows]

    def record_evidence_episode(
        self,
        *,
        relation_id: str,
        episode_id: str,
        source_kind: str,
        source_ref: str,
        source_revision_id: str,
        longitudinal_anchor_id: str,
        member_count: int,
        grouping_basis: str,
        event_time_start: str | None = None,
        event_time_end: str | None = None,
        longitudinal_anchor_credit: float = 1.0,
        runtime_eligible: bool = True,
        metadata: dict[str, Any] | None = None,
        actor: str = "system",
    ) -> dict[str, Any]:
        """Persist an episode as one longitudinal evidence anchor.

        Member events remain individually queryable, but longitudinal replication
        is counted at the episode level. Replaying the same deterministic episode
        is idempotent and cannot mint a second longitudinal anchor.
        """
        require_non_dashboard_evidence(
            source_kind=source_kind, source_ref=source_ref,
            provenance={"metadata": metadata},
        )
        relation_id = _clean(relation_id, 300)
        episode_id = _clean(episode_id, 500)
        source_kind = _clean(source_kind, 120).lower()
        source_ref = _clean(source_ref, 1600)
        source_revision_id = _clean(source_revision_id, 500)
        longitudinal_anchor_id = _clean(longitudinal_anchor_id, 500)
        grouping_basis = _clean(grouping_basis, 200)
        if not all(
            (
                relation_id,
                episode_id,
                source_kind,
                source_ref,
                source_revision_id,
                longitudinal_anchor_id,
                grouping_basis,
            )
        ):
            raise ValueError("required evidence episode fields are missing")
        require_offline_ui_telemetry(source_kind, provenance=metadata)
        if story_availability_provenance(source_kind, provenance=metadata):
            raise ValueError(STORY_AVAILABILITY_ERROR + ": availability has no episode credit")
        count = int(member_count)
        if count < 1:
            raise ValueError("evidence episode member_count must be positive")
        credit = max(0.0, min(1.0, float(longitudinal_anchor_credit)))
        start = _clean(event_time_start, 120) or None
        end = _clean(event_time_end, 120) or None
        if start and end and end < start:
            raise ValueError("evidence episode end precedes start")
        ts = now()

        with self.connect() as c:
            if c.execute(
                "SELECT 1 FROM relations WHERE relation_id=?",
                (relation_id,),
            ).fetchone() is None:
                raise KeyError(relation_id)

            existing = c.execute(
                "SELECT * FROM evidence_episodes WHERE episode_id=?",
                (episode_id,),
            ).fetchone()
            if existing is not None:
                identity = (
                    str(existing["relation_id"]),
                    str(existing["source_kind"]),
                    str(existing["source_ref"]),
                    str(existing["source_revision_id"]),
                    str(existing["longitudinal_anchor_id"]),
                )
                expected = (
                    relation_id,
                    source_kind,
                    source_ref,
                    source_revision_id,
                    longitudinal_anchor_id,
                )
                if identity != expected:
                    raise ValueError(
                        "evidence episode id is already bound to another source"
                    )
                item = dict(existing)
                item["metadata"] = _decode(
                    item.pop("metadata_json"),
                    {},
                )
                item["runtime_eligible"] = bool(
                    item.get("runtime_eligible", 1)
                )
                item["deduplicated"] = True
                return item

            c.execute(
                """
                INSERT INTO evidence_episodes(
                    episode_id,relation_id,source_kind,source_ref,
                    source_revision_id,longitudinal_anchor_id,
                    event_time_start,event_time_end,member_count,
                    longitudinal_anchor_credit,grouping_basis,
                    runtime_eligible,metadata_json,created_at,updated_at
                ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                """,
                (
                    episode_id,
                    relation_id,
                    source_kind,
                    source_ref,
                    source_revision_id,
                    longitudinal_anchor_id,
                    start,
                    end,
                    count,
                    credit,
                    grouping_basis,
                    1 if runtime_eligible else 0,
                    _json(metadata or {}),
                    ts,
                    ts,
                ),
            )
            self._audit(
                c,
                relation_id,
                "EVIDENCE_EPISODE_RECORDED",
                "evidence_episode",
                episode_id,
                actor=actor,
                payload={
                    "source_kind": source_kind,
                    "source_ref": source_ref,
                    "source_revision_id": source_revision_id,
                    "longitudinal_anchor_id": longitudinal_anchor_id,
                    "member_count": count,
                    "longitudinal_anchor_credit": credit,
                    "grouping_basis": grouping_basis,
                    "runtime_eligible": bool(runtime_eligible),
                },
            )
            row = c.execute(
                "SELECT * FROM evidence_episodes WHERE episode_id=?",
                (episode_id,),
            ).fetchone()

        item = dict(row)
        item["metadata"] = _decode(item.pop("metadata_json"), {})
        item["runtime_eligible"] = bool(item.get("runtime_eligible", 1))
        item["deduplicated"] = False
        return item

    def list_evidence_episodes(
        self,
        relation_id: str,
        *,
        limit: int = 500,
    ) -> list[dict[str, Any]]:
        with self.connect() as c:
            rows = c.execute(
                """
                SELECT * FROM evidence_episodes
                WHERE relation_id=?
                ORDER BY event_time_start,created_at,episode_id
                LIMIT ?
                """,
                (
                    _clean(relation_id, 300),
                    max(1, min(5000, int(limit))),
                ),
            ).fetchall()
        result = []
        for row in rows:
            item = dict(row)
            item["metadata"] = _decode(item.pop("metadata_json"), {})
            item["runtime_eligible"] = bool(
                item.get("runtime_eligible", 1)
            )
            item["deduplicated"] = False
            result.append(item)
        return result

    def record_event(
        self,
        *,
        relation_id: str,
        source_kind: str,
        source_ref: str,
        source_revision_id: str,
        evidence_unit_id: str,
        event_time: str,
        available_to_engine_at: str,
        source_tier: str,
        modality: str,
        summary: str,
        event_timezone: str | None = None,
        event_origin: str = "native",
        runtime_eligible: bool = True,
        episode_id: str | None = None,
        channel: str | None = None,
        actor_person_id: str | None = None,
        target_person_id: str | None = None,
        concurrent_group: str | None = None,
        causal_parent_ids: Iterable[str] = (),
        coverage: dict[str, Any] | None = None,
        source_cursor: dict[str, Any] | None = None,
        metadata: dict[str, Any] | None = None,
        supersedes_event_id: str | None = None,
        actor: str = "system",
    ) -> dict[str, Any]:
        require_non_dashboard_evidence(
            source_kind=source_kind, source_ref=source_ref,
            provenance={"metadata": metadata, "source_cursor": source_cursor, "source_tier": source_tier, "event_origin": event_origin},
        )
        relation_id = _clean(relation_id, 300)
        source_kind = _clean(source_kind, 120).lower()
        source_ref = _clean(source_ref, 1600)
        source_revision_id = _clean(source_revision_id, 500)
        evidence_unit_id = _clean(evidence_unit_id, 500)
        event_time = _clean(event_time, 120)
        available = _clean(available_to_engine_at, 120)
        tier = _clean(source_tier, 20).lower()
        origin = _clean(event_origin, 80).lower()
        modality = _clean(modality, 100).lower()
        if not all((relation_id, source_kind, source_ref, source_revision_id,
                    evidence_unit_id, event_time, available, modality)):
            raise ValueError("required event identity/time fields are missing")
        if tier not in SOURCE_TIERS:
            raise ValueError("unsupported source_tier")
        if origin not in EVENT_ORIGINS:
            raise ValueError("unsupported event_origin")
        ts = now()
        clock = _bitemporal_clock_descriptor(
            event_time=event_time,
            available_to_engine_at=available,
            ingested_at=ts,
            event_timezone=event_timezone,
            strict=True,
        )
        event_time = str(clock["event_time"])
        available = str(clock["available_to_engine_at"])
        event_metadata = dict(metadata or {})
        require_offline_ui_telemetry(source_kind, modality, provenance={
            "metadata": metadata, "coverage": coverage, "source_cursor": source_cursor})
        story_only = story_availability_provenance(source_kind, modality, provenance={
            "metadata": metadata, "coverage": coverage, "source_cursor": source_cursor})
        if story_only:
            if episode_id:
                raise ValueError(STORY_AVAILABILITY_ERROR + ": availability has no episode credit")
            if supersedes_event_id:
                raise ValueError(STORY_AVAILABILITY_ERROR + ": availability cannot supersede evidence")
            # Native callers must not attach a separate message/view receipt
            # to this availability-only event. Retain the source separately.
            for container in (coverage, metadata, source_cursor):
                if not isinstance(container, dict):
                    continue
                for field in ("seen_at", "seen_by", "seen_receipts", "telegram_seen_at",
                              "telegram_read_receipts", "telegram_delivery",
                              "story_viewed", "viewed_at", "viewed_by", "story_view_receipt",
                              "telegram_story_view_receipt", "story_reaction_receipt"):
                    value = container.get(field)
                    if value is not None and value != "" and value != [] and value != {}:
                        raise ValueError(STORY_AVAILABILITY_ERROR + ": separate availability from " + field)
            runtime_eligible = False
            event_metadata["contextual_telemetry_kind"] = "story_availability"
        event_metadata["bitemporal_clock"] = clock
        with self.connect() as c:
            if c.execute(
                "SELECT 1 FROM relations WHERE relation_id=?", (relation_id,)
            ).fetchone() is None:
                raise KeyError(relation_id)
            existing = c.execute(
                """
                SELECT * FROM evidence_events
                WHERE source_kind=? AND source_ref=? AND source_revision_id=?
                  AND evidence_unit_id=?
                """,
                (source_kind, source_ref, source_revision_id, evidence_unit_id),
            ).fetchone()
            if existing is not None:
                if story_only and (existing["relation_id"] != relation_id
                        or existing["runtime_eligible"] or existing["episode_id"]
                        or not story_availability_provenance(
                            existing["source_kind"], existing["modality"],
                            provenance=_decode(existing["metadata_json"], {}))):
                    raise ValueError(STORY_AVAILABILITY_ERROR + ": conflicting existing event; review required")
                return self._event(existing, deduplicated=True)
            if supersedes_event_id:
                prior = c.execute(
                    "SELECT relation_id FROM evidence_events WHERE event_id=?",
                    (supersedes_event_id,),
                ).fetchone()
                if prior is None:
                    raise KeyError(supersedes_event_id)
                if prior["relation_id"] != relation_id:
                    raise ValueError("superseded event belongs to another relation")
            event_id = "rel-event-" + uuid.uuid4().hex
            c.execute(
                """
                INSERT INTO evidence_events(
                    event_id,relation_id,source_kind,source_ref,source_revision_id,
                    evidence_unit_id,episode_id,event_origin,source_tier,
                    runtime_eligible,modality,
                    channel,actor_person_id,target_person_id,event_time,
                    available_to_engine_at,ingested_at,concurrent_group,
                    causal_parent_ids_json,coverage_json,source_cursor_json,
                    summary,metadata_json,supersedes_event_id
                ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                """,
                (
                    event_id, relation_id, source_kind, source_ref,
                    source_revision_id, evidence_unit_id,
                    _clean(episode_id, 500) or None, origin, tier,
                    1 if runtime_eligible else 0, modality,
                    _clean(channel, 300) or None,
                    _clean(actor_person_id, 300) or None,
                    _clean(target_person_id, 300) or None,
                    event_time, available, ts,
                    _clean(concurrent_group, 300) or None,
                    _json([_clean(x, 300) for x in causal_parent_ids if _clean(x, 300)]),
                    _json(coverage or {}),
                    _json(source_cursor or {}),
                    _clean(summary, 8000),
                    _json(event_metadata),
                    _clean(supersedes_event_id, 300) or None,
                ),
            )
            self._audit(
                c, relation_id, "EVIDENCE_RECORDED", "evidence_event", event_id,
                actor=actor,
                payload={
                    "source_kind": source_kind,
                    "source_ref": source_ref,
                    "source_revision_id": source_revision_id,
                    "evidence_unit_id": evidence_unit_id,
                    "source_tier": tier,
                    "runtime_eligible": bool(runtime_eligible),
                    "event_time": event_time,
                    "available_to_engine_at": available,
                    "ingested_at": ts,
                    "bitemporal_clock_schema": BITEMPORAL_CLOCK_SCHEMA,
                    "late_recovered": bool(clock["late_recovered"]),
                },
            )
            row = c.execute(
                "SELECT * FROM evidence_events WHERE event_id=?", (event_id,)
            ).fetchone()
        return self._event(row, deduplicated=False)

    @staticmethod
    def _event(row: sqlite3.Row, *, deduplicated: bool = False) -> dict[str, Any]:
        item = dict(row)
        item["causal_parent_ids"] = _decode(item.pop("causal_parent_ids_json"), [])
        item["coverage"] = _decode(item.pop("coverage_json"), {})
        item["source_cursor"] = _decode(item.pop("source_cursor_json"), {})
        item["metadata"] = _decode(item.pop("metadata_json"), {})
        item["runtime_eligible"] = bool(item.get("runtime_eligible", 1))
        clock = (
            item["metadata"].get("bitemporal_clock")
            if isinstance(item.get("metadata"), dict)
            and isinstance(item["metadata"].get("bitemporal_clock"), dict)
            else None
        )
        if clock is None:
            timezone_hint = (
                item["metadata"].get("source_timezone")
                if isinstance(item.get("metadata"), dict)
                else None
            )
            clock = _bitemporal_clock_descriptor(
                event_time=item.get("event_time"),
                available_to_engine_at=item.get("available_to_engine_at"),
                ingested_at=item.get("ingested_at"),
                event_timezone=timezone_hint,
                strict=False,
            )
        item["bitemporal_clock"] = clock
        item["deduplicated"] = deduplicated
        return item

    @staticmethod
    def _text_payload(row: sqlite3.Row) -> dict[str, Any]:
        item = dict(row)
        raw_text = item["raw_text"]
        computed = hashlib.sha256(
            raw_text.encode("utf-8")
        ).hexdigest()
        normalized = item.get("normalized_text")
        normalized_computed = (
            hashlib.sha256(normalized.encode("utf-8")).hexdigest()
            if isinstance(normalized, str)
            else None
        )
        item["schema"] = RAW_TEXT_SCHEMA
        item["normalization_performed"] = isinstance(
            normalized,
            str,
        )
        item["raw_text_hash_verified"] = (
            computed == item["raw_text_sha256"]
        )
        item["normalized_text_hash_verified"] = (
            normalized_computed
            == item.get("normalized_text_sha256")
            if normalized_computed is not None
            else item.get("normalized_text_sha256") is None
        )
        item["authority"] = {
            "owner": "evidence_engine_text_decoder",
            "raw_text_is_immutable": True,
            "normalization_is_separate": True,
            "derived_engines_may_rewrite_raw_text": False,
            "presentation_may_rewrite_raw_text": False,
        }
        return item

    def record_text_evidence(
        self,
        *,
        relation_id: str,
        event_id: str,
        raw_text: str,
        content_origin: str,
        expected_sha256: str | None = None,
        normalized_text: str | None = None,
        normalization_schema: str | None = None,
        actor: str = "system",
    ) -> dict[str, Any]:
        """Persist exact decoded source text without trimming or normalization."""
        require_non_dashboard_evidence(content_origin=content_origin)
        require_nonrelational_chat_ui(content_origin)
        require_nonrelational_morphology(content_origin)
        relation_id = _clean(relation_id, 300)
        event_id = _clean(event_id, 300)
        content_origin = _clean(content_origin, 300)
        expected = _clean(expected_sha256, 64).lower() or None
        if not relation_id or not event_id or not content_origin:
            raise ValueError(
                "text evidence relation, event, and content_origin are required"
            )
        if not isinstance(raw_text, str):
            raise ValueError("raw_text must be a string")
        if normalized_text is not None and not isinstance(
            normalized_text,
            str,
        ):
            raise ValueError("normalized_text must be a string or null")

        raw_bytes = raw_text.encode("utf-8")
        raw_hash = hashlib.sha256(raw_bytes).hexdigest()
        if expected is not None and expected != raw_hash:
            raise ValueError(
                "raw_text SHA-256 does not match the source descriptor"
            )
        normalized_hash = (
            hashlib.sha256(
                normalized_text.encode("utf-8")
            ).hexdigest()
            if normalized_text is not None
            else None
        )
        normalization = (
            _clean(normalization_schema, 300) or None
        )
        if normalized_text is not None and not normalization:
            raise ValueError(
                "normalized_text requires normalization_schema"
            )
        if normalized_text is None and normalization:
            raise ValueError(
                "normalization_schema requires normalized_text"
            )

        with self.connect() as c:
            event = c.execute(
                """
                SELECT relation_id,source_kind,source_ref,source_revision_id,
                       evidence_unit_id,metadata_json,source_cursor_json,modality,coverage_json
                FROM evidence_events
                WHERE event_id=?
                """,
                (event_id,),
            ).fetchone()
            if event is None:
                raise KeyError(event_id)
            if event["relation_id"] != relation_id:
                raise ValueError(
                    "text evidence event belongs to another relation"
                )
            require_nonrelational_chat_ui(event["source_kind"], event["modality"], provenance={
                "metadata": _decode(event["metadata_json"], {}),
                "coverage": _decode(event["coverage_json"], {}),
                "source_cursor": _decode(event["source_cursor_json"], {})})
            require_nonrelational_morphology(event["source_kind"], event["modality"], provenance={
                "metadata": _decode(event["metadata_json"], {}),
                "coverage": _decode(event["coverage_json"], {}),
                "source_cursor": _decode(event["source_cursor_json"], {})})
            require_non_dashboard_evidence(
                source_kind=event["source_kind"], source_ref=event["source_ref"],
                provenance={"metadata": _decode(event["metadata_json"], {}),
                            "source_cursor": _decode(event["source_cursor_json"], {})},
            )
            existing = c.execute(
                """
                SELECT * FROM evidence_text_payloads
                WHERE event_id=?
                """,
                (event_id,),
            ).fetchone()
            if existing is not None:
                same = (
                    existing["raw_text"] == raw_text
                    and existing["raw_text_sha256"] == raw_hash
                    and existing["content_origin"] == content_origin
                    and existing["normalized_text"] == normalized_text
                    and existing["normalization_schema"]
                    == normalization
                )
                if not same:
                    raise ValueError(
                        "raw text payload is immutable for this event"
                    )
                item = self._text_payload(existing)
                item["deduplicated"] = True
                return item

            text_payload_id = "rel-text-" + uuid.uuid4().hex
            created_at = now()
            c.execute(
                """
                INSERT INTO evidence_text_payloads(
                    text_payload_id,relation_id,event_id,raw_text,
                    raw_text_sha256,utf8_byte_length,character_length,
                    content_origin,source_encoding,normalized_text,
                    normalized_text_sha256,normalization_schema,created_at
                ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)
                """,
                (
                    text_payload_id,
                    relation_id,
                    event_id,
                    raw_text,
                    raw_hash,
                    len(raw_bytes),
                    len(raw_text),
                    content_origin,
                    "utf-8",
                    normalized_text,
                    normalized_hash,
                    normalization,
                    created_at,
                ),
            )
            self._audit(
                c,
                relation_id,
                "RAW_TEXT_PRESERVED",
                "evidence_text_payload",
                text_payload_id,
                actor=actor,
                payload={
                    "schema": RAW_TEXT_SCHEMA,
                    "event_id": event_id,
                    "source_ref": event["source_ref"],
                    "source_revision_id": event[
                        "source_revision_id"
                    ],
                    "evidence_unit_id": event[
                        "evidence_unit_id"
                    ],
                    "raw_text_sha256": raw_hash,
                    "utf8_byte_length": len(raw_bytes),
                    "character_length": len(raw_text),
                    "content_origin": content_origin,
                    "normalization_performed": (
                        normalized_text is not None
                    ),
                    "raw_text_mutated": False,
                },
            )
            row = c.execute(
                """
                SELECT * FROM evidence_text_payloads
                WHERE text_payload_id=?
                """,
                (text_payload_id,),
            ).fetchone()
        item = self._text_payload(row)
        item["deduplicated"] = False
        return item

    def text_evidence_for_event(
        self,
        event_id: str,
    ) -> dict[str, Any]:
        event_id = _clean(event_id, 300)
        with self.connect() as c:
            row = c.execute(
                """
                SELECT * FROM evidence_text_payloads
                WHERE event_id=?
                """,
                (event_id,),
            ).fetchone()
        if row is None:
            raise KeyError(event_id)
        item = self._text_payload(row)
        item["deduplicated"] = False
        return item

    @staticmethod
    def _text_correction_sequence(
        row: sqlite3.Row,
    ) -> dict[str, Any]:
        item = dict(row)
        item["target_span"] = _decode(
            item.pop("target_span_json"),
            None,
        )
        item["basis"] = _decode(item.pop("basis_json"), {})
        item["schema"] = TEXT_CORRECTION_SEQUENCE_SCHEMA
        item["confidence"] = float(item["confidence"])
        item["authority"] = {
            "owner": "evidence_engine_text_decoder",
            "raw_messages_preserved": True,
            "raw_messages_superseded": False,
            "normalized_interpretation_is_separate": True,
            "sequence_is_single_semantic_evidence_unit": True,
            "wall_state_auto_mutated": False,
        }
        return item

    def record_text_correction_sequence(
        self,
        *,
        relation_id: str,
        sequence_key: str,
        original_event_id: str,
        correction_event_id: str,
        classification: str,
        interpretation_status: str,
        confidence: float,
        normalized_interpretation: str | None = None,
        normalization_schema: str | None = None,
        target_span: dict[str, Any] | None = None,
        basis: dict[str, Any] | None = None,
        actor: str = "system",
    ) -> dict[str, Any]:
        relation_id = _clean(relation_id, 300)
        sequence_key = _clean(sequence_key, 500)
        original_event_id = _clean(original_event_id, 300)
        correction_event_id = _clean(correction_event_id, 300)
        classification = _clean(classification, 120)
        interpretation_status = _clean(
            interpretation_status,
            120,
        )
        normalization_schema = (
            _clean(normalization_schema, 300) or None
        )
        normalized = (
            normalized_interpretation
            if isinstance(normalized_interpretation, str)
            else None
        )
        if not all(
            (
                relation_id,
                sequence_key,
                original_event_id,
                correction_event_id,
                classification,
                interpretation_status,
            )
        ):
            raise ValueError(
                "text correction sequence identity is required"
            )
        if original_event_id == correction_event_id:
            raise ValueError(
                "text correction sequence requires distinct events"
            )
        if not 0 <= float(confidence) <= 1:
            raise ValueError(
                "text correction sequence confidence must be 0..1"
            )
        if normalized is not None and not normalization_schema:
            raise ValueError(
                "normalized correction interpretation requires schema"
            )
        if normalized is None and normalization_schema:
            raise ValueError(
                "normalization schema requires normalized interpretation"
            )

        with self.connect() as c:
            events = c.execute(
                """
                SELECT event_id,relation_id,ingest_sequence
                FROM evidence_events
                WHERE event_id IN (?,?)
                """,
                (original_event_id, correction_event_id),
            ).fetchall()
            if len(events) != 2:
                raise KeyError(
                    "text correction sequence event lineage is missing"
                )
            if any(
                row["relation_id"] != relation_id
                for row in events
            ):
                raise ValueError(
                    "text correction sequence crosses relations"
                )
            sequence_by_event = {
                str(row["event_id"]): int(row["ingest_sequence"])
                for row in events
            }
            if (
                sequence_by_event[original_event_id]
                >= sequence_by_event[correction_event_id]
            ):
                raise ValueError(
                    "text correction sequence must follow source order"
                )
            payload_rows = c.execute(
                """
                SELECT text_payload_id,event_id
                FROM evidence_text_payloads
                WHERE event_id IN (?,?)
                """,
                (original_event_id, correction_event_id),
            ).fetchall()
            payload_by_event = {
                str(row["event_id"]): str(row["text_payload_id"])
                for row in payload_rows
            }
            if (
                original_event_id not in payload_by_event
                or correction_event_id not in payload_by_event
            ):
                raise ValueError(
                    "text correction sequence requires exact raw text payloads"
                )
            existing = c.execute(
                """
                SELECT * FROM evidence_text_correction_sequences
                WHERE sequence_key=?
                   OR (
                        original_event_id=?
                        AND correction_event_id=?
                   )
                """,
                (
                    sequence_key,
                    original_event_id,
                    correction_event_id,
                ),
            ).fetchone()
            if existing is not None:
                item = self._text_correction_sequence(existing)
                same = (
                    item["sequence_key"] == sequence_key
                    and item["relation_id"] == relation_id
                    and item["original_event_id"] == original_event_id
                    and item["correction_event_id"]
                    == correction_event_id
                    and item["classification"] == classification
                    and item["interpretation_status"]
                    == interpretation_status
                    and item["confidence"] == float(confidence)
                    and item["normalized_interpretation"]
                    == normalized
                    and item["normalization_schema"]
                    == normalization_schema
                    and item["target_span"] == (target_span or None)
                    and item["basis"] == (basis or {})
                )
                if not same:
                    raise ValueError(
                        "text correction sequence key is already bound "
                        "to different semantics"
                    )
                item["deduplicated"] = True
                return item

            sequence_id = "rel-text-correction-" + uuid.uuid4().hex
            created_at = now()
            c.execute(
                """
                INSERT INTO evidence_text_correction_sequences(
                    sequence_id,sequence_key,relation_id,
                    original_event_id,correction_event_id,
                    original_text_payload_id,correction_text_payload_id,
                    classification,interpretation_status,confidence,
                    normalized_interpretation,normalization_schema,
                    target_span_json,basis_json,created_at
                ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                """,
                (
                    sequence_id,
                    sequence_key,
                    relation_id,
                    original_event_id,
                    correction_event_id,
                    payload_by_event[original_event_id],
                    payload_by_event[correction_event_id],
                    classification,
                    interpretation_status,
                    float(confidence),
                    normalized,
                    normalization_schema,
                    _json(target_span or None),
                    _json(basis or {}),
                    created_at,
                ),
            )
            self._audit(
                c,
                relation_id,
                "TEXT_CORRECTION_SEQUENCE_RECORDED",
                "evidence_text_correction_sequence",
                sequence_id,
                actor=actor,
                payload={
                    "schema": TEXT_CORRECTION_SEQUENCE_SCHEMA,
                    "sequence_key": sequence_key,
                    "original_event_id": original_event_id,
                    "correction_event_id": correction_event_id,
                    "classification": classification,
                    "interpretation_status": interpretation_status,
                    "confidence": float(confidence),
                    "raw_messages_mutated": False,
                    "raw_messages_superseded": False,
                    "normalized_interpretation_is_separate": True,
                    "wall_state_auto_mutated": False,
                },
            )
            row = c.execute(
                """
                SELECT * FROM evidence_text_correction_sequences
                WHERE sequence_id=?
                """,
                (sequence_id,),
            ).fetchone()
        item = self._text_correction_sequence(row)
        item["deduplicated"] = False
        return item

    def text_correction_sequences(
        self,
        relation_id: str,
        *,
        event_id: str | None = None,
        limit: int = 200,
    ) -> list[dict[str, Any]]:
        relation_id = _clean(relation_id, 300)
        event_id = _clean(event_id, 300) or None
        limit = max(1, min(2000, int(limit)))
        with self.connect() as c:
            if c.execute(
                "SELECT 1 FROM relations WHERE relation_id=?",
                (relation_id,),
            ).fetchone() is None:
                raise KeyError(relation_id)
            if event_id:
                rows = c.execute(
                    """
                    SELECT * FROM evidence_text_correction_sequences
                    WHERE relation_id=?
                      AND (
                        original_event_id=?
                        OR correction_event_id=?
                      )
                    ORDER BY created_at DESC,sequence_id DESC
                    LIMIT ?
                    """,
                    (relation_id, event_id, event_id, limit),
                ).fetchall()
            else:
                rows = c.execute(
                    """
                    SELECT * FROM evidence_text_correction_sequences
                    WHERE relation_id=?
                    ORDER BY created_at DESC,sequence_id DESC
                    LIMIT ?
                    """,
                    (relation_id, limit),
                ).fetchall()
        return [
            self._text_correction_sequence(row)
            for row in rows
        ]

    def events_as_known_at(
        self,
        relation_id: str,
        knowledge_cutoff: str,
        *,
        limit: int = 1000,
    ) -> dict[str, Any]:
        """Return the chronology that was legitimately knowable at a cutoff.

        EventTime controls historical placement; AvailableToEngineAt controls
        epistemic eligibility. IngestedAt remains an audit clock and does not
        backdate newly recovered evidence into prior knowledge.
        """
        relation_id = _clean(relation_id, 300)
        cutoff_text = _clean(knowledge_cutoff, 120)
        cutoff = _instant(cutoff_text, "knowledge_cutoff")
        limit = max(1, min(10000, int(limit)))
        with self.connect() as c:
            if c.execute(
                "SELECT 1 FROM relations WHERE relation_id=?",
                (relation_id,),
            ).fetchone() is None:
                raise KeyError(relation_id)
            rows = c.execute(
                """
                SELECT * FROM evidence_events
                WHERE relation_id=?
                ORDER BY ingest_sequence
                """,
                (relation_id,),
            ).fetchall()

        known: list[dict[str, Any]] = []
        excluded_after_cutoff = 0
        unresolved_clocks = 0
        for row in rows:
            item = self._event(row)
            clock = item.get("bitemporal_clock") or {}
            if str(clock.get("status") or "") != "valid":
                unresolved_clocks += 1
                continue
            available = _instant(
                clock.get("available_to_engine_at_utc"),
                "available_to_engine_at_utc",
            )
            if available > cutoff:
                excluded_after_cutoff += 1
                continue
            known.append(item)

        known.sort(
            key=lambda item: (
                _instant(
                    (item.get("bitemporal_clock") or {}).get("event_time_utc"),
                    "event_time_utc",
                ),
                int(item.get("ingest_sequence") or 0),
            )
        )
        truncated = len(known) > limit
        known = known[:limit]
        return {
            "ok": unresolved_clocks == 0,
            "schema": "MSC-EVIDENCE-BITEMPORAL-KNOWLEDGE-VIEW-1.0",
            "relation_id": relation_id,
            "knowledge_cutoff": cutoff_text,
            "events": known,
            "summary": {
                "known_event_count": len(known),
                "excluded_available_after_cutoff": excluded_after_cutoff,
                "unresolved_clock_count": unresolved_clocks,
                "truncated": truncated,
            },
            "policy": {
                "chronology_axis": "event_time",
                "knowledge_axis": "available_to_engine_at",
                "persistence_audit_axis": "ingested_at",
                "late_recovered_evidence_rewrites_prior_knowledge": False,
                "event_time_order_does_not_override_knowledge_cutoff": True,
            },
        }

    def start_transaction(
        self,
        *,
        relation_id: str,
        runtime_snapshot_id: str,
        idempotency_key: str,
        event_id: str | None = None,
        mode: str = "live",
        model_epoch: str = "epoch-1",
        architecture_version: str = ARCHITECTURE,
        pre_snapshot_id: str | None = None,
        actor: str = "system",
    ) -> dict[str, Any]:
        mode = _clean(mode, 40).lower()
        if mode not in TX_MODES:
            raise ValueError("unsupported transaction mode")
        key = _clean(idempotency_key, 500)
        if not key:
            raise ValueError("idempotency_key is required")
        ts = now()
        with self.connect() as c:
            existing = c.execute(
                "SELECT * FROM runtime_transactions WHERE idempotency_key=?", (key,)
            ).fetchone()
            if existing is not None:
                return dict(existing)
            if c.execute(
                "SELECT 1 FROM relations WHERE relation_id=?", (relation_id,)
            ).fetchone() is None:
                raise KeyError(relation_id)
            if event_id and c.execute(
                "SELECT 1 FROM evidence_events WHERE event_id=? AND relation_id=?",
                (event_id, relation_id),
            ).fetchone() is None:
                raise KeyError(event_id)
            tx_id = "rel-tx-" + uuid.uuid4().hex
            c.execute(
                """
                INSERT INTO runtime_transactions VALUES(
                    ?,?,?,?,?,?,?,'prepare',?,?,NULL,NULL,NULL,?,?
                )
                """,
                (
                    tx_id, relation_id, event_id,
                    _clean(runtime_snapshot_id, 500),
                    _clean(model_epoch, 200) or "epoch-1",
                    _clean(architecture_version, 200) or ARCHITECTURE,
                    mode, key, _clean(pre_snapshot_id, 300) or None, ts, ts,
                ),
            )
            self._audit(
                c, relation_id, "TRANSACTION_PREPARED", "transaction", tx_id,
                actor=actor, payload={"mode": mode, "event_id": event_id},
            )
            row = c.execute(
                "SELECT * FROM runtime_transactions WHERE transaction_id=?", (tx_id,)
            ).fetchone()
        return dict(row)

    def set_transaction_state(
        self,
        transaction_id: str,
        state: str,
        *,
        post_snapshot_id: str | None = None,
        abort_reason: str = "",
        actor: str = "system",
    ) -> dict[str, Any]:
        state = _clean(state, 40).lower()
        if state not in TX_STATES:
            raise ValueError("unsupported transaction state")
        with self.connect() as c:
            row = c.execute(
                "SELECT * FROM runtime_transactions WHERE transaction_id=?",
                (transaction_id,),
            ).fetchone()
            if row is None:
                raise KeyError(transaction_id)
            current = str(row["state"])
            allowed = {
                "prepare": {"validated", "aborted"},
                "validated": {"committed", "aborted"},
                "committed": set(),
                "aborted": set(),
            }
            if state != current and state not in allowed.get(current, set()):
                raise ValueError(f"invalid transaction transition {current}->{state}")
            commit_id = row["commit_id"]
            if state == "committed" and not commit_id:
                commit_id = "rel-commit-" + uuid.uuid4().hex
            ts = now()
            c.execute(
                """
                UPDATE runtime_transactions
                SET state=?,post_snapshot_id=?,commit_id=?,abort_reason=?,updated_at=?
                WHERE transaction_id=?
                """,
                (
                    state,
                    _clean(post_snapshot_id, 300) or row["post_snapshot_id"],
                    commit_id,
                    _clean(abort_reason, 3000) if state == "aborted" else "",
                    ts,
                    transaction_id,
                ),
            )
            self._audit(
                c, row["relation_id"], f"TRANSACTION_{state.upper()}",
                "transaction", transaction_id, actor=actor,
                payload={"commit_id": commit_id, "post_snapshot_id": post_snapshot_id},
            )
            updated = c.execute(
                "SELECT * FROM runtime_transactions WHERE transaction_id=?",
                (transaction_id,),
            ).fetchone()
        return dict(updated)

    def record_decision(
        self,
        *,
        relation_id: str,
        engine: str,
        decision_kind: str,
        decision: Any,
        confidence: float,
        source_tier: str,
        model_epoch: str,
        decision_schema: str,
        prestate: dict[str, Any],
        event_id: str | None = None,
        source: dict[str, Any] | None = None,
        architecture_version: str = ARCHITECTURE,
        accepted: bool = True,
        supersedes_decision_id: str | None = None,
        actor: str = "system",
    ) -> dict[str, Any]:
        relation_id = _clean(relation_id, 300)
        engine = _clean(engine, 80).lower()
        kind = _clean(decision_kind, 200)
        tier = _clean(source_tier, 20).lower()
        model = _clean(model_epoch, 200)
        schema = _clean(decision_schema, 300)
        architecture = _clean(architecture_version, 200)
        source_input = source if isinstance(source, dict) else {}
        prestate_input = prestate if isinstance(prestate, dict) else {}
        supersedes = _clean(supersedes_decision_id, 300) or None

        if engine not in DECISION_ENGINES:
            raise ValueError("unsupported decision engine")
        if tier not in SOURCE_TIERS:
            raise ValueError("unsupported source_tier")
        if not kind:
            raise ValueError("decision_kind is required")
        if not model:
            raise ValueError("model_epoch is required")
        if not schema:
            raise ValueError("decision_schema is required")
        if not architecture:
            raise ValueError("architecture_version is required")
        if not prestate_input:
            raise ValueError("derived decision prestate is required")
        if not event_id and not source_input:
            raise ValueError(
                "derived decision requires event_id or explicit source provenance"
            )
        if not accepted and supersedes:
            raise ValueError(
                "an unaccepted decision cannot supersede an accepted decision"
            )

        confidence = _clamp01(confidence)
        with self.connect() as c:
            if c.execute(
                "SELECT 1 FROM relations WHERE relation_id=?",
                (relation_id,),
            ).fetchone() is None:
                raise KeyError(relation_id)

            event = None
            if event_id:
                event = c.execute(
                    """
                    SELECT * FROM evidence_events
                    WHERE event_id=? AND relation_id=?
                    """,
                    (event_id, relation_id),
                ).fetchone()
                if event is None:
                    raise KeyError(event_id)

            source_payload: dict[str, Any]
            if event is not None:
                event_item = self._event(event)
                source_payload = {
                    "event_id": event_item["event_id"],
                    "source_kind": event_item["source_kind"],
                    "source_ref": event_item["source_ref"],
                    "source_revision_id": event_item["source_revision_id"],
                    "evidence_unit_id": event_item["evidence_unit_id"],
                    "event_origin": event_item["event_origin"],
                    "source_tier": event_item["source_tier"],
                    "event_time": event_item["event_time"],
                    "available_to_engine_at": (
                        event_item["available_to_engine_at"]
                    ),
                    "ingested_at": event_item["ingested_at"],
                    "bitemporal_clock": event_item.get(
                        "bitemporal_clock"
                    ),
                }
                if source_input:
                    source_payload["additional_source_refs"] = source_input
            else:
                source_ref = _clean(
                    source_input.get("source_ref"),
                    1600,
                )
                source_revision = _clean(
                    source_input.get("source_revision_id"),
                    500,
                )
                if not source_ref or not source_revision:
                    raise ValueError(
                        "explicit decision source requires source_ref "
                        "and source_revision_id"
                    )
                source_payload = dict(source_input)
                source_payload["source_ref"] = source_ref
                source_payload["source_revision_id"] = source_revision

            prestate_payload = dict(prestate_input)
            prestate_snapshot_id = _clean(
                prestate_payload.get("snapshot_id"),
                300,
            )
            if prestate_snapshot_id:
                snapshot = c.execute(
                    """
                    SELECT * FROM snapshots
                    WHERE snapshot_id=? AND relation_id=?
                    """,
                    (prestate_snapshot_id, relation_id),
                ).fetchone()
                if snapshot is None:
                    raise KeyError(prestate_snapshot_id)
                coordinates = c.execute(
                    """
                    SELECT * FROM snapshot_coordinates
                    WHERE snapshot_id=?
                    ORDER BY node_key,coordinate_key
                    """,
                    (prestate_snapshot_id,),
                ).fetchall()
                snapshot_payload = {
                    "snapshot_id": snapshot["snapshot_id"],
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
                    "coordinates": [dict(row) for row in coordinates],
                }
                prestate_payload = {
                    "basis": "relational_snapshot",
                    "snapshot": snapshot_payload,
                    "snapshot_sha256": hashlib.sha256(
                        _json(snapshot_payload).encode("utf-8")
                    ).hexdigest(),
                    "declared": prestate_input,
                }
            else:
                prestate_payload = {
                    "basis": "explicit_prestate",
                    "state": prestate_payload,
                    "prestate_sha256": hashlib.sha256(
                        _json(prestate_payload).encode("utf-8")
                    ).hexdigest(),
                }

            current = c.execute(
                """
                SELECT * FROM derived_decisions
                WHERE relation_id=? AND event_id IS ? AND engine=?
                  AND decision_kind=? AND accepted=1 AND active=1
                ORDER BY version DESC LIMIT 1
                """,
                (relation_id, event_id, engine, kind),
            ).fetchone()

            prior = None
            if supersedes:
                prior = c.execute(
                    """
                    SELECT * FROM derived_decisions
                    WHERE decision_id=?
                    """,
                    (supersedes,),
                ).fetchone()
                if prior is None:
                    raise KeyError(supersedes)
                if prior["relation_id"] != relation_id:
                    raise ValueError(
                        "superseded decision belongs to another relation"
                    )
                if (
                    prior["event_id"] != event_id
                    or prior["engine"] != engine
                    or prior["decision_kind"] != kind
                ):
                    raise ValueError(
                        "superseded decision must be in the same "
                        "event/engine/decision-kind lineage"
                    )
                if not bool(prior["accepted"]) or not bool(prior["active"]):
                    raise ValueError(
                        "superseded decision must be the active accepted version"
                    )

            if accepted and current is not None:
                if supersedes != current["decision_id"]:
                    raise ValueError(
                        "accepted decision version must explicitly supersede "
                        "the current accepted decision"
                    )
            elif accepted and supersedes:
                raise ValueError(
                    "supersedes_decision_id does not name the current "
                    "accepted decision"
                )

            version_row = c.execute(
                """
                SELECT MAX(version) v FROM derived_decisions
                WHERE relation_id=? AND event_id IS ? AND engine=?
                  AND decision_kind=?
                """,
                (relation_id, event_id, engine, kind),
            ).fetchone()
            version = int(version_row["v"] or 0) + 1
            decision_id = "rel-decision-" + uuid.uuid4().hex
            created_at = now()

            fingerprint_payload = {
                "relation_id": relation_id,
                "event_id": event_id,
                "engine": engine,
                "decision_kind": kind,
                "version": version,
                "decision": decision,
                "confidence": confidence,
                "source_tier": tier,
                "model_epoch": model,
                "decision_schema": schema,
                "architecture_version": architecture,
                "source": source_payload,
                "prestate": prestate_payload,
                "accepted": bool(accepted),
                "supersedes_decision_id": supersedes,
            }
            fingerprint = hashlib.sha256(
                _json(fingerprint_payload).encode("utf-8")
            ).hexdigest()

            c.execute(
                """
                INSERT INTO derived_decisions(
                    decision_id,relation_id,event_id,engine,decision_kind,
                    version,decision_json,confidence,source_tier,model_epoch,
                    record_schema,decision_schema,architecture_version,
                    source_json,prestate_json,record_fingerprint,
                    accepted,active,supersedes_decision_id,
                    superseded_by_decision_id,created_at
                ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                """,
                (
                    decision_id,
                    relation_id,
                    event_id,
                    engine,
                    kind,
                    version,
                    _json(decision),
                    confidence,
                    tier,
                    model,
                    DERIVED_DECISION_RECORD_SCHEMA,
                    schema,
                    architecture,
                    _json(source_payload),
                    _json(prestate_payload),
                    fingerprint,
                    1 if accepted else 0,
                    1 if accepted else 0,
                    supersedes,
                    None,
                    created_at,
                ),
            )
            if accepted and supersedes:
                c.execute(
                    """
                    UPDATE derived_decisions
                    SET active=0,superseded_by_decision_id=?
                    WHERE decision_id=?
                    """,
                    (decision_id, supersedes),
                )
                self._audit(
                    c,
                    relation_id,
                    "DERIVED_DECISION_SUPERSEDED",
                    "derived_decision",
                    supersedes,
                    actor=actor,
                    payload={
                        "superseded_by_decision_id": decision_id,
                        "engine": engine,
                        "decision_kind": kind,
                        "prior_version": int(prior["version"]),
                        "new_version": version,
                    },
                )

            self._audit(
                c,
                relation_id,
                "DERIVED_DECISION_RECORDED",
                "derived_decision",
                decision_id,
                actor=actor,
                payload={
                    "engine": engine,
                    "decision_kind": kind,
                    "version": version,
                    "accepted": bool(accepted),
                    "active": bool(accepted),
                    "record_schema": DERIVED_DECISION_RECORD_SCHEMA,
                    "decision_schema": schema,
                    "model_epoch": model,
                    "architecture_version": architecture,
                    "record_fingerprint": fingerprint,
                    "source_event_id": event_id,
                    "supersedes_decision_id": supersedes,
                },
            )
            row = c.execute(
                "SELECT * FROM derived_decisions WHERE decision_id=?",
                (decision_id,),
            ).fetchone()
        return self._decision(row)

    @staticmethod
    def _decision(row: sqlite3.Row) -> dict[str, Any]:
        item = dict(row)
        item["decision"] = _decode(item.pop("decision_json"), {})
        item["source"] = _decode(item.pop("source_json", "{}"), {})
        item["prestate"] = _decode(item.pop("prestate_json", "{}"), {})
        item["accepted"] = bool(item["accepted"])
        item["active"] = bool(item.get("active", item["accepted"]))
        item["record_complete"] = bool(
            item.get("record_schema") == DERIVED_DECISION_RECORD_SCHEMA
            and item.get("decision_schema")
            and item.get("model_epoch")
            and item.get("architecture_version")
            and item["source"]
            and item["prestate"]
            and item.get("record_fingerprint")
        )
        item["authority"] = {
            "store": "evidence_engine_decision_store",
            "interpretation_owner": item.get("engine"),
            "downstream_presentation_may_redefine": False,
            "source_evidence_mutated": False,
            "supersession_crosses_lineage": False,
        }
        return item

    def decision_records(
        self,
        relation_id: str,
        *,
        active_only: bool = False,
        limit: int = 200,
    ) -> list[dict[str, Any]]:
        relation_id = _clean(relation_id, 300)
        limit = max(1, min(2000, int(limit)))
        with self.connect() as c:
            if c.execute(
                "SELECT 1 FROM relations WHERE relation_id=?",
                (relation_id,),
            ).fetchone() is None:
                raise KeyError(relation_id)
            where = "relation_id=?"
            params: list[Any] = [relation_id]
            if active_only:
                where += " AND accepted=1 AND active=1"
            rows = c.execute(
                f"""
                SELECT * FROM derived_decisions
                WHERE {where}
                ORDER BY created_at DESC,version DESC
                LIMIT ?
                """,
                (*params, limit),
            ).fetchall()
        return [self._decision(row) for row in rows]

    def reanalyze_decision(
        self,
        *,
        relation_id: str,
        prior_decision_id: str,
        decision: Any,
        confidence: float,
        model_epoch: str,
        decision_schema: str,
        rationale: str,
        validation: dict[str, Any],
        architecture_version: str = ARCHITECTURE,
        actor: str = "owner",
    ) -> dict[str, Any]:
        """Accept one explicit historical reinterpretation as a new version.

        Reanalysis is not replay and is never automatic. The currently active
        accepted decision is compared against the new interpretation under an
        explicitly approved owner-engine validation receipt. Raw source and
        historical replay records remain immutable.
        """
        relation_id = _clean(relation_id, 300)
        prior_decision_id = _clean(prior_decision_id, 300)
        new_model = _clean(model_epoch, 200)
        new_schema = _clean(decision_schema, 300)
        new_architecture = _clean(architecture_version, 200)
        rationale_text = _clean(rationale, 8000)
        validation_input = (
            dict(validation)
            if isinstance(validation, dict)
            else {}
        )

        if not relation_id or not prior_decision_id:
            raise ValueError(
                "relation_id and prior_decision_id are required"
            )
        if not new_model or not new_schema or not new_architecture:
            raise ValueError(
                "reanalysis requires model, decision schema, and "
                "architecture versions"
            )
        if not rationale_text:
            raise ValueError("reanalysis rationale is required")
        if not validation_input:
            raise ValueError(
                "historical reanalysis requires an owner validation receipt"
            )

        with self.connect() as c:
            prior_row = c.execute(
                """
                SELECT * FROM derived_decisions
                WHERE decision_id=? AND relation_id=?
                """,
                (prior_decision_id, relation_id),
            ).fetchone()
            if prior_row is None:
                raise KeyError(prior_decision_id)
            prior = self._decision(prior_row)
            if not prior["accepted"] or not prior["active"]:
                raise ValueError(
                    "historical reanalysis requires the active accepted "
                    "decision version"
                )

            event = None
            if prior.get("event_id"):
                event_row = c.execute(
                    """
                    SELECT * FROM evidence_events
                    WHERE event_id=? AND relation_id=?
                    """,
                    (prior["event_id"], relation_id),
                ).fetchone()
                if event_row is None:
                    raise KeyError(prior["event_id"])
                event = self._event(event_row)

        validation_status = _clean(
            validation_input.get("status"),
            80,
        ).lower()
        owner_engine = _clean(
            validation_input.get("owner_engine"),
            80,
        ).lower()
        validated_by = _clean(
            validation_input.get("validated_by"),
            300,
        )
        validation_id = _clean(
            validation_input.get("validation_id"),
            300,
        )
        if validation_status != "approved":
            raise ValueError(
                "historical reanalysis validation status must be approved"
            )
        if owner_engine != prior["engine"]:
            raise ValueError(
                "historical reanalysis must be approved by the owning engine"
            )
        if not validated_by or not validation_id:
            raise ValueError(
                "historical reanalysis validation requires validation_id "
                "and validated_by"
            )

        version_changed = any(
            (
                str(prior.get("model_epoch") or "") != new_model,
                str(prior.get("decision_schema") or "") != new_schema,
                str(prior.get("architecture_version") or "")
                != new_architecture,
            )
        )
        if not version_changed:
            raise ValueError(
                "historical reanalysis requires a changed model, decision "
                "schema, or architecture version"
            )

        validation_receipt = {
            "validation_id": validation_id,
            "status": "approved",
            "owner_engine": owner_engine,
            "validated_by": validated_by,
            "validated_at": (
                _clean(validation_input.get("validated_at"), 120)
                or now()
            ),
            "basis": (
                validation_input.get("basis")
                if isinstance(validation_input.get("basis"), dict)
                else {}
            ),
        }
        prior_snapshot = {
            "decision_id": prior["decision_id"],
            "event_id": prior.get("event_id"),
            "engine": prior["engine"],
            "decision_kind": prior["decision_kind"],
            "version": int(prior["version"]),
            "decision": prior["decision"],
            "confidence": prior["confidence"],
            "source_tier": prior["source_tier"],
            "model_epoch": prior["model_epoch"],
            "record_schema": prior.get("record_schema"),
            "decision_schema": prior.get("decision_schema"),
            "architecture_version": prior.get(
                "architecture_version"
            ),
            "record_fingerprint": prior.get(
                "record_fingerprint"
            ),
            "created_at": prior["created_at"],
        }
        prestate = {
            "mode": "historical_reanalysis",
            "prior_decision": prior_snapshot,
            "prior_decision_sha256": hashlib.sha256(
                _json(prior_snapshot).encode("utf-8")
            ).hexdigest(),
            "validation": validation_receipt,
            "rationale": rationale_text,
            "source_event_clock": (
                event.get("bitemporal_clock")
                if event is not None
                else None
            ),
            "historical_replay_must_preserve_prior_version": True,
        }
        source = (
            dict(prior.get("source") or {})
            if isinstance(prior.get("source"), dict)
            else {}
        )
        source.update(
            {
                "reanalysis_of_decision_id": prior["decision_id"],
                "prior_record_fingerprint": prior.get(
                    "record_fingerprint"
                ),
                "validation_id": validation_id,
            }
        )

        new_decision = self.record_decision(
            relation_id=relation_id,
            event_id=prior.get("event_id"),
            engine=prior["engine"],
            decision_kind=prior["decision_kind"],
            decision=decision,
            confidence=confidence,
            source_tier=prior["source_tier"],
            model_epoch=new_model,
            decision_schema=new_schema,
            prestate=prestate,
            source=source,
            architecture_version=new_architecture,
            accepted=True,
            supersedes_decision_id=prior["decision_id"],
            actor=actor,
        )

        with self.connect() as c:
            self._audit(
                c,
                relation_id,
                "HISTORICAL_REANALYSIS_ACCEPTED",
                "derived_decision",
                new_decision["decision_id"],
                actor=actor,
                payload={
                    "schema": REANALYSIS_SCHEMA,
                    "prior_decision_id": prior["decision_id"],
                    "new_decision_id": new_decision[
                        "decision_id"
                    ],
                    "engine": prior["engine"],
                    "decision_kind": prior["decision_kind"],
                    "prior_version": int(prior["version"]),
                    "new_version": int(new_decision["version"]),
                    "prior_model_epoch": prior[
                        "model_epoch"
                    ],
                    "new_model_epoch": new_model,
                    "prior_decision_schema": prior.get(
                        "decision_schema"
                    ),
                    "new_decision_schema": new_schema,
                    "validation_id": validation_id,
                    "validated_by": validated_by,
                    "raw_source_mutated": False,
                    "live_state_auto_mutated": False,
                },
            )

        return {
            "ok": True,
            "schema": REANALYSIS_SCHEMA,
            "mode": "reanalysis",
            "status": "accepted",
            "relation_id": relation_id,
            "source_event": event,
            "prior_decision": prior,
            "new_decision": new_decision,
            "validation": validation_receipt,
            "rationale": rationale_text,
            "effects": {
                "new_derived_version_created": True,
                "prior_decision_erased": False,
                "raw_source_mutated": False,
                "calibration_auto_changed": False,
                "snapshot_auto_changed": False,
                "live_state_auto_mutated": False,
                "prior_forecast_knowledge_rewritten": False,
            },
            "policy": {
                "replay_is_not_reanalysis": True,
                "reanalysis_requires_explicit_validation": True,
                "validation_owner_must_match_decision_engine": True,
                "source_and_prior_decision_are_frozen_inputs": True,
                "new_interpretation_is_versioned": True,
                "historical_replay_preserves_prior_version_by_cutoff": True,
                "downstream_recompute_requires_separate_owner_action": True,
            },
        }

    @staticmethod
    def _correction(row: sqlite3.Row) -> dict[str, Any]:
        item = dict(row)
        item["claim"] = _decode(item.pop("claim_json"), {})
        item["source_recheck"] = _decode(
            item.pop("source_recheck_json"),
            {},
        )
        item["owner_validation"] = _decode(
            item.pop("owner_validation_json"),
            {},
        )
        return item

    def correction_records(
        self,
        relation_id: str,
        *,
        limit: int = 200,
    ) -> list[dict[str, Any]]:
        relation_id = _clean(relation_id, 300)
        limit = max(1, min(2000, int(limit)))
        with self.connect() as c:
            if c.execute(
                "SELECT 1 FROM relations WHERE relation_id=?",
                (relation_id,),
            ).fetchone() is None:
                raise KeyError(relation_id)
            rows = c.execute(
                """
                SELECT * FROM user_corrections
                WHERE relation_id=?
                ORDER BY created_at DESC,correction_id DESC
                LIMIT ?
                """,
                (relation_id, limit),
            ).fetchall()
        return [self._correction(row) for row in rows]

    def ingest_user_correction(
        self,
        *,
        relation_id: str,
        claim: dict[str, Any],
        source_ref: str,
        source_revision_id: str,
        correction_time: str,
        source_recheck: dict[str, Any],
        idempotency_key: str,
        target_event_id: str | None = None,
        target_decision_id: str | None = None,
        replacement_decision: Any = None,
        replacement_confidence: float | None = None,
        owner_validation: dict[str, Any] | None = None,
        source_tier: str = "tier2",
        available_to_engine_at: str | None = None,
        event_timezone: str | None = None,
        model_epoch: str | None = None,
        decision_schema: str | None = None,
        architecture_version: str | None = None,
        actor: str = "owner",
    ) -> dict[str, Any]:
        """Record a user correction without rewriting its target source.

        The correction is new evidence. It may create a new derived decision
        version only after source re-check and owning-engine validation.
        Downstream recomputation is disclosed, never performed implicitly.
        """
        relation_id = _clean(relation_id, 300)
        source_ref = _clean(source_ref, 1600)
        source_revision_id = _clean(source_revision_id, 500)
        correction_time = _clean(correction_time, 120)
        available = _clean(
            available_to_engine_at or correction_time,
            120,
        )
        idempotency = _clean(idempotency_key, 500)
        tier = _clean(source_tier, 20).lower()
        claim_payload = dict(claim) if isinstance(claim, dict) else {}
        recheck = (
            dict(source_recheck)
            if isinstance(source_recheck, dict)
            else {}
        )
        owner_receipt = (
            dict(owner_validation)
            if isinstance(owner_validation, dict)
            else {}
        )
        target_event_id = _clean(target_event_id, 300) or None
        target_decision_id = _clean(target_decision_id, 300) or None

        if not relation_id or not source_ref or not source_revision_id:
            raise ValueError(
                "correction relation and source provenance are required"
            )
        if not correction_time or not idempotency:
            raise ValueError(
                "correction_time and idempotency_key are required"
            )
        if tier not in SOURCE_TIERS:
            raise ValueError("unsupported source_tier")
        if not claim_payload:
            raise ValueError("correction claim is required")
        if not target_event_id and not target_decision_id:
            raise ValueError(
                "correction must target an evidence event or derived decision"
            )

        recheck_status = _clean(recheck.get("status"), 80).lower()
        rechecked_by = _clean(recheck.get("checked_by"), 300)
        if recheck_status not in {"verified", "conflict_preserved"}:
            raise ValueError(
                "source_recheck status must be verified or conflict_preserved"
            )
        if not rechecked_by:
            raise ValueError("source_recheck.checked_by is required")
        recheck_receipt = {
            **recheck,
            "status": recheck_status,
            "checked_by": rechecked_by,
            "checked_at": (
                _clean(recheck.get("checked_at"), 120)
                or now()
            ),
            "raw_source_mutated": False,
        }

        with self.connect() as c:
            if c.execute(
                "SELECT 1 FROM relations WHERE relation_id=?",
                (relation_id,),
            ).fetchone() is None:
                raise KeyError(relation_id)

            target_event = None
            if target_event_id:
                row = c.execute(
                    """
                    SELECT * FROM evidence_events
                    WHERE event_id=? AND relation_id=?
                    """,
                    (target_event_id, relation_id),
                ).fetchone()
                if row is None:
                    raise KeyError(target_event_id)
                target_event = self._event(row)

            prior_decision = None
            if target_decision_id:
                row = c.execute(
                    """
                    SELECT * FROM derived_decisions
                    WHERE decision_id=? AND relation_id=?
                    """,
                    (target_decision_id, relation_id),
                ).fetchone()
                if row is None:
                    raise KeyError(target_decision_id)
                prior_decision = self._decision(row)
                prior_event_id = prior_decision.get("event_id")
                if (
                    target_event_id
                    and prior_event_id
                    and target_event_id != prior_event_id
                ):
                    raise ValueError(
                        "correction event and decision targets must share lineage"
                    )
                if not target_event_id and prior_event_id:
                    target_event_id = prior_event_id
                    row = c.execute(
                        """
                        SELECT * FROM evidence_events
                        WHERE event_id=? AND relation_id=?
                        """,
                        (target_event_id, relation_id),
                    ).fetchone()
                    target_event = (
                        self._event(row)
                        if row is not None
                        else None
                    )

            existing = c.execute(
                """
                SELECT * FROM user_corrections
                WHERE idempotency_key=?
                """,
                (idempotency,),
            ).fetchone()
            if existing is not None:
                correction = self._correction(existing)
                event_row = c.execute(
                    "SELECT * FROM evidence_events WHERE event_id=?",
                    (correction["correction_event_id"],),
                ).fetchone()
                if event_row is None:
                    raise RuntimeError(
                        "correction event lineage is missing"
                    )
                decision_row = (
                    c.execute(
                        """
                        SELECT * FROM derived_decisions
                        WHERE decision_id=?
                        """,
                        (correction["derived_decision_id"],),
                    ).fetchone()
                    if correction.get("derived_decision_id")
                    else None
                )
                existing_recheck = correction["source_recheck"]
                existing_owner = correction["owner_validation"]
                replacement_matches = (
                    (
                        replacement_decision is None
                        and decision_row is None
                    )
                    or (
                        replacement_decision is not None
                        and decision_row is not None
                        and self._decision(decision_row)["decision"]
                        == replacement_decision
                    )
                )
                same_request = (
                    correction["relation_id"] == relation_id
                    and correction.get("target_event_id")
                    == target_event_id
                    and correction.get("target_decision_id")
                    == target_decision_id
                    and correction["claim"] == claim_payload
                    and str(event_row["source_ref"]) == source_ref
                    and str(event_row["source_revision_id"])
                    == source_revision_id
                    and str(event_row["source_tier"]) == tier
                    and existing_recheck.get("status")
                    == recheck_status
                    and existing_recheck.get("checked_by")
                    == rechecked_by
                    and replacement_matches
                )
                if replacement_decision is not None:
                    same_request = (
                        same_request
                        and existing_owner.get("status")
                        == _clean(owner_receipt.get("status"), 80).lower()
                        and existing_owner.get("owner_engine")
                        == _clean(
                            owner_receipt.get("owner_engine"),
                            80,
                        ).lower()
                        and existing_owner.get("validation_id")
                        == _clean(
                            owner_receipt.get("validation_id"),
                            300,
                        )
                        and existing_owner.get("validated_by")
                        == _clean(
                            owner_receipt.get("validated_by"),
                            300,
                        )
                    )
                if not same_request:
                    raise ValueError(
                        "idempotency_key is already bound to a different "
                        "user correction"
                    )
                return {
                    "ok": True,
                    "schema": USER_CORRECTION_SCHEMA,
                    "deduplicated": True,
                    "correction": correction,
                    "correction_event": self._event(event_row),
                    "new_decision": (
                        self._decision(decision_row)
                        if decision_row is not None
                        else None
                    ),
                }

            if prior_decision is not None and (
                not prior_decision["accepted"]
                or not prior_decision["active"]
            ):
                raise ValueError(
                    "correction target decision must be active and accepted"
                )

        wants_replacement = replacement_decision is not None
        validation_receipt: dict[str, Any] = {}
        if wants_replacement:
            if prior_decision is None:
                raise ValueError(
                    "replacement decision requires target_decision_id"
                )
            validation_status = _clean(
                owner_receipt.get("status"),
                80,
            ).lower()
            owner_engine = _clean(
                owner_receipt.get("owner_engine"),
                80,
            ).lower()
            validation_id = _clean(
                owner_receipt.get("validation_id"),
                300,
            )
            validated_by = _clean(
                owner_receipt.get("validated_by"),
                300,
            )
            if validation_status != "approved":
                raise ValueError(
                    "correction replacement requires approved owner validation"
                )
            if owner_engine != prior_decision["engine"]:
                raise ValueError(
                    "correction replacement must be approved by owning engine"
                )
            if not validation_id or not validated_by:
                raise ValueError(
                    "owner validation requires validation_id and validated_by"
                )
            validation_receipt = {
                **owner_receipt,
                "status": "approved",
                "owner_engine": owner_engine,
                "validation_id": validation_id,
                "validated_by": validated_by,
                "validated_at": (
                    _clean(owner_receipt.get("validated_at"), 120)
                    or now()
                ),
            }

        correction_id = "rel-correction-" + uuid.uuid4().hex
        event_identity = hashlib.sha256(
            idempotency.encode("utf-8")
        ).hexdigest()
        correction_event = self.record_event(
            relation_id=relation_id,
            source_kind="user_correction",
            source_ref=source_ref,
            source_revision_id=source_revision_id,
            evidence_unit_id="user-correction:" + event_identity,
            event_time=correction_time,
            available_to_engine_at=available,
            event_timezone=event_timezone,
            source_tier=tier,
            modality="user_correction",
            summary=(
                _clean(claim_payload.get("summary"), 8000)
                or "User correction received."
            ),
            causal_parent_ids=(
                [target_event_id]
                if target_event_id
                else []
            ),
            metadata={
                "schema": USER_CORRECTION_SCHEMA,
                "correction_id": correction_id,
                "claim": claim_payload,
                "source_recheck": recheck_receipt,
                "target_event_id": target_event_id,
                "target_decision_id": target_decision_id,
                "raw_source_mutated": False,
            },
            actor=actor,
        )

        new_decision = None
        status = "recorded_pending_owner_recompute"
        if wants_replacement and prior_decision is not None:
            prior_snapshot = {
                "decision_id": prior_decision["decision_id"],
                "version": int(prior_decision["version"]),
                "decision": prior_decision["decision"],
                "record_fingerprint": prior_decision.get(
                    "record_fingerprint"
                ),
                "model_epoch": prior_decision["model_epoch"],
                "decision_schema": prior_decision.get(
                    "decision_schema"
                ),
                "architecture_version": prior_decision.get(
                    "architecture_version"
                ),
            }
            new_decision = self.record_decision(
                relation_id=relation_id,
                event_id=prior_decision.get("event_id"),
                engine=prior_decision["engine"],
                decision_kind=prior_decision["decision_kind"],
                decision=replacement_decision,
                confidence=(
                    replacement_confidence
                    if replacement_confidence is not None
                    else prior_decision["confidence"]
                ),
                source_tier=tier,
                model_epoch=(
                    _clean(model_epoch, 200)
                    or prior_decision["model_epoch"]
                ),
                decision_schema=(
                    _clean(decision_schema, 300)
                    or prior_decision["decision_schema"]
                ),
                architecture_version=(
                    _clean(architecture_version, 200)
                    or prior_decision["architecture_version"]
                    or ARCHITECTURE
                ),
                prestate={
                    "mode": "user_correction",
                    "prior_decision": prior_snapshot,
                    "correction_event_id": correction_event[
                        "event_id"
                    ],
                    "correction_claim": claim_payload,
                    "source_recheck": recheck_receipt,
                    "owner_validation": validation_receipt,
                    "raw_source_mutated": False,
                },
                source={
                    "correction_event_id": correction_event[
                        "event_id"
                    ],
                    "correction_source_ref": source_ref,
                    "correction_source_revision_id": (
                        source_revision_id
                    ),
                },
                accepted=True,
                supersedes_decision_id=prior_decision[
                    "decision_id"
                ],
                actor=actor,
            )
            status = "derived_version_created"

        downstream: dict[str, list[str]] = {
            "action_observation_ids": [],
            "formal_state_ids": [],
            "process_state_ids": [],
        }
        if target_decision_id:
            with self.connect() as c:
                downstream["action_observation_ids"] = [
                    str(row["action_id"])
                    for row in c.execute(
                        """
                        SELECT action_id FROM action_observations
                        WHERE relation_id=? AND decision_id=?
                        ORDER BY created_at,action_id
                        """,
                        (relation_id, target_decision_id),
                    ).fetchall()
                ]
                downstream["formal_state_ids"] = [
                    str(row["formal_state_id"])
                    for row in c.execute(
                        """
                        SELECT formal_state_id FROM formal_state_records
                        WHERE relation_id=? AND source_decision_id=?
                        ORDER BY created_at,formal_state_id
                        """,
                        (relation_id, target_decision_id),
                    ).fetchall()
                ]
                downstream["process_state_ids"] = [
                    str(row["process_state_id"])
                    for row in c.execute(
                        """
                        SELECT process_state_id FROM process_state_records
                        WHERE relation_id=? AND source_decision_id=?
                        ORDER BY created_at,process_state_id
                        """,
                        (relation_id, target_decision_id),
                    ).fetchall()
                ]

        with self.connect() as c:
            c.execute(
                """
                INSERT INTO user_corrections(
                    correction_id,relation_id,correction_event_id,
                    target_event_id,target_decision_id,claim_json,
                    source_recheck_json,owner_validation_json,status,
                    derived_decision_id,idempotency_key,created_at
                ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)
                """,
                (
                    correction_id,
                    relation_id,
                    correction_event["event_id"],
                    target_event_id,
                    target_decision_id,
                    _json(claim_payload),
                    _json(recheck_receipt),
                    _json(validation_receipt),
                    status,
                    (
                        new_decision["decision_id"]
                        if new_decision is not None
                        else None
                    ),
                    idempotency,
                    now(),
                ),
            )
            self._audit(
                c,
                relation_id,
                "USER_CORRECTION_INGESTED",
                "user_correction",
                correction_id,
                actor=actor,
                payload={
                    "schema": USER_CORRECTION_SCHEMA,
                    "correction_event_id": correction_event[
                        "event_id"
                    ],
                    "target_event_id": target_event_id,
                    "target_decision_id": target_decision_id,
                    "status": status,
                    "derived_decision_id": (
                        new_decision["decision_id"]
                        if new_decision is not None
                        else None
                    ),
                    "raw_source_mutated": False,
                    "downstream_recompute_required": any(
                        downstream.values()
                    ),
                },
            )
            row = c.execute(
                """
                SELECT * FROM user_corrections
                WHERE correction_id=?
                """,
                (correction_id,),
            ).fetchone()

        return {
            "ok": True,
            "schema": USER_CORRECTION_SCHEMA,
            "deduplicated": False,
            "correction": self._correction(row),
            "correction_event": correction_event,
            "target_event": target_event,
            "prior_decision": prior_decision,
            "new_decision": new_decision,
            "affected_downstream": downstream,
            "effects": {
                "raw_source_mutated": False,
                "target_event_superseded": False,
                "derived_version_created": (
                    new_decision is not None
                ),
                "downstream_recompute_required": any(
                    downstream.values()
                ),
                "downstream_recomputed_automatically": False,
                "calibration_auto_changed": False,
                "live_state_auto_mutated": False,
            },
            "policy": {
                "correction_is_new_evidence": True,
                "raw_source_remains_immutable": True,
                "source_recheck_required": True,
                "derived_replacement_requires_owning_engine": True,
                "prior_decision_history_preserved": True,
                "affected_downstream_recompute_is_owner_governed": True,
            },
        }

    @staticmethod
    def _r_action_ladder_item(
        row: sqlite3.Row,
    ) -> dict[str, Any]:
        item = dict(row)
        item["feature_manifest"] = _decode(
            item.pop("feature_manifest_json"),
            {},
        )
        item["matched_rungs"] = _decode(
            item.pop("matched_rungs_json"),
            [],
        )
        item["review_flags"] = _decode(
            item.pop("review_flags_json"),
            [],
        )
        item["source_manifest"] = _decode(
            item.pop("source_manifest_json"),
            {},
        )
        item["metadata"] = _decode(
            item.pop("metadata_json"),
            {},
        )
        item["schema"] = R_ACTION_LADDER_SCHEMA
        item["owner"] = "ActionSensor/RLadder"
        item["selected_rung_code"] = (
            "R" + str(item["selected_rung"])
            if item["selected_rung"] is not None
            else None
        )
        return item

    @staticmethod
    def _r_action_feature_manifest(
        features: dict[str, Any],
    ) -> dict[str, Any]:
        if not isinstance(features, dict):
            raise ValueError(
                R_ACTION_LADDER_ERROR
                + ": romantic_action_features must be an object"
            )
        unknown = sorted(
            set(str(key) for key in features)
            - R_ACTION_FEATURE_KEYS
            - {"romantic_coding_present"}
        )
        if unknown:
            raise ValueError(
                R_ACTION_LADDER_ERROR
                + ": unsupported romantic action feature(s): "
                + ",".join(unknown)
            )
        normalized: dict[str, Any] = {
            "romantic_coding_present": None,
        }
        if "romantic_coding_present" in features:
            value = features["romantic_coding_present"]
            if not isinstance(value, bool):
                raise ValueError(
                    R_ACTION_LADDER_ERROR
                    + ": romantic_coding_present must be boolean"
                )
            normalized["romantic_coding_present"] = value
        for key in sorted(R_ACTION_FEATURE_KEYS):
            value = features.get(key)
            if value is not None and not isinstance(value, bool):
                raise ValueError(
                    R_ACTION_LADDER_ERROR
                    + ": feature flags must be boolean"
                )
            normalized[key] = bool(value) if value is not None else False
        return normalized

    @staticmethod
    def _r_action_ladder_projection(
        feature_manifest: dict[str, Any],
    ) -> tuple[
        list[str],
        int | None,
        str | None,
        str | None,
        str,
        list[str],
        dict[str, Any],
    ]:
        matched_numbers = [
            rung
            for rung, spec in R_ACTION_LADDER.items()
            if rung > 0
            and feature_manifest.get(spec["feature_key"]) is True
        ]
        coding = feature_manifest.get(
            "romantic_coding_present"
        )
        if matched_numbers and coding is False:
            raise ValueError(
                R_ACTION_LADDER_ERROR
                + ": romantic feature flags conflict with "
                "romantic_coding_present=false"
            )

        review_flags: list[str] = []
        if matched_numbers:
            selected_rung = max(matched_numbers)
            matched_rungs = [
                "R" + str(value)
                for value in sorted(matched_numbers)
            ]
            status = "CLASSIFIED"
            if selected_rung in {5, 6}:
                review_flags.append(
                    "R5_R6_ORDER_REVIEW_PRESSURE"
                )
            if selected_rung in {9, 10}:
                review_flags.append(
                    "R9_R10_SPARSE_POST_BREAKUP_ANCHORS"
                )
        elif coding is False:
            selected_rung = 0
            matched_rungs = ["R0"]
            status = "CLASSIFIED"
        else:
            selected_rung = None
            matched_rungs = []
            status = "UNKNOWN_NO_DATA"

        if selected_rung is None:
            semantic_class = None
            working_definition = None
        else:
            spec = R_ACTION_LADDER[selected_rung]
            semantic_class = str(spec["semantic_class"])
            working_definition = str(spec["definition"])

        metadata = {
            "source_capability": "CAP-122",
            "source_contract_class": "EXPLICIT",
            "source_schema": R_ACTION_SEMANTIC_SOURCE_SCHEMA,
            "semantic_schema_status":
                "PROVISIONAL_RUN_ELIGIBLE_REVIEW_CONTROLLED",
            "work_type": "ENGINE",
            "owner": "ActionSensor/RLadder",
            "action_rung_is_wall_magnitude": False,
            "action_rung_is_rc_mode": False,
            "action_rung_is_consent": False,
            "action_rung_is_relationship_state": False,
            "r10_replaces_formal_selection": False,
            "r10_feeds_dc_rel_evaluation_only": True,
            "rung_meanings_auto_rewritten": False,
            "threshold_values_are_semantics": False,
            "threshold_calibration_performed": False,
            "initiator_inferred_from_rung": False,
            "driver_inferred_from_rung": False,
            "receive_inferred_from_rung": False,
            "reciprocity_inferred_from_rung": False,
            "sustain_inferred_from_rung": False,
            "reinitiation_inferred_from_rung": False,
            "escalation_inferred_from_rung": False,
            "consent_inferred_from_rung": False,
            "gate_state_mutated": False,
            "wall_state_mutated": False,
            "formal_selection_mutated": False,
            "relationship_state_mutated": False,
            "source_evidence_mutated": False,
            "live_lane_mutated": False,
            "historical_lane_mutated": False,
        }
        return (
            matched_rungs,
            selected_rung,
            semantic_class,
            working_definition,
            status,
            review_flags,
            metadata,
        )

    @staticmethod
    def _r_action_source_manifest(
        event: dict[str, Any],
    ) -> dict[str, Any]:
        return {
            "event_id": event["event_id"],
            "source_kind": event["source_kind"],
            "source_ref": event["source_ref"],
            "source_revision_id":
                event["source_revision_id"],
            "evidence_unit_id":
                event["evidence_unit_id"],
            "event_origin": event["event_origin"],
            "source_tier": event["source_tier"],
            "runtime_eligible":
                bool(event["runtime_eligible"]),
            "event_time": event["event_time"],
            "available_to_engine_at":
                event["available_to_engine_at"],
            "ingested_at": event["ingested_at"],
        }

    @staticmethod
    def _r_action_ladder_manifest_sha256(
        *,
        relation_id: str,
        event_id: str,
        actor_person_id: str | None,
        target_person_id: str | None,
        feature_manifest: dict[str, Any],
        source_manifest: dict[str, Any],
        selected_rung: int | None,
        status: str,
    ) -> str:
        return hashlib.sha256(
            _json(
                {
                    "relation_id": relation_id,
                    "event_id": event_id,
                    "actor_person_id": actor_person_id,
                    "target_person_id": target_person_id,
                    "semantic_schema":
                        R_ACTION_SEMANTIC_SOURCE_SCHEMA,
                    "feature_manifest": feature_manifest,
                    "source_manifest": source_manifest,
                    "selected_rung": selected_rung,
                    "status": status,
                }
            ).encode("utf-8")
        ).hexdigest()

    @staticmethod
    def _r_action_ladder_fingerprint(
        *,
        source_manifest_sha256: str,
        matched_rungs: list[str],
        semantic_class: str | None,
        working_definition: str | None,
        review_flags: list[str],
        metadata: dict[str, Any],
    ) -> str:
        return hashlib.sha256(
            _json(
                {
                    "source_manifest_sha256":
                        source_manifest_sha256,
                    "matched_rungs": matched_rungs,
                    "semantic_class": semantic_class,
                    "working_definition": working_definition,
                    "review_flags": review_flags,
                    "metadata": metadata,
                }
            ).encode("utf-8")
        ).hexdigest()

    def classify_r_action_ladder(
        self,
        *,
        relation_id: str,
        event_id: str,
        romantic_action_features: dict[str, Any],
        actor_person_id: str | None = None,
        target_person_id: str | None = None,
        note: str = "",
        actor: str = "system",
    ) -> dict[str, Any]:
        relation_id = _clean(relation_id, 300)
        event_id = _clean(event_id, 300)
        if not relation_id or not event_id:
            raise ValueError(
                R_ACTION_LADDER_ERROR
                + ": relation_id and event_id are required"
            )
        feature_manifest = self._r_action_feature_manifest(
            romantic_action_features
        )
        (
            matched_rungs,
            selected_rung,
            semantic_class,
            working_definition,
            status,
            review_flags,
            metadata,
        ) = self._r_action_ladder_projection(
            feature_manifest
        )

        with self.connect() as c:
            row = c.execute(
                """
                SELECT * FROM evidence_events
                WHERE relation_id=? AND event_id=?
                """,
                (relation_id, event_id),
            ).fetchone()
        if row is None:
            raise KeyError(event_id)
        event = self._event(row)
        resolved_actor = (
            _clean(actor_person_id, 300)
            or event.get("actor_person_id")
            or None
        )
        resolved_target = (
            _clean(target_person_id, 300)
            or event.get("target_person_id")
            or None
        )
        source_manifest = self._r_action_source_manifest(
            event
        )
        source_manifest_sha256 = (
            self._r_action_ladder_manifest_sha256(
                relation_id=relation_id,
                event_id=event_id,
                actor_person_id=resolved_actor,
                target_person_id=resolved_target,
                feature_manifest=feature_manifest,
                source_manifest=source_manifest,
                selected_rung=selected_rung,
                status=status,
            )
        )
        assessment_fingerprint = (
            self._r_action_ladder_fingerprint(
                source_manifest_sha256=
                    source_manifest_sha256,
                matched_rungs=matched_rungs,
                semantic_class=semantic_class,
                working_definition=working_definition,
                review_flags=review_flags,
                metadata=metadata,
            )
        )

        with self.connect() as c:
            rows = c.execute(
                """
                SELECT * FROM r_action_ladder_assessments
                WHERE assessment_fingerprint=?
                ORDER BY created_at ASC
                """,
                (assessment_fingerprint,),
            ).fetchall()
        for row in rows:
            item = self._r_action_ladder_item(row)
            verification = (
                self.verify_r_action_ladder_assessment(
                    item["assessment_id"]
                )
            )
            if not verification["ok"]:
                raise RuntimeError(
                    R_ACTION_LADDER_ERROR
                    + ": existing ladder readback verification failed"
                )
            item["verification"] = verification
            item["deduplicated"] = True
            return item

        assessment_id = (
            "rel-r-ladder-" + uuid.uuid4().hex
        )
        with self.connect() as c:
            c.execute(
                """
                INSERT INTO r_action_ladder_assessments(
                    assessment_id,relation_id,event_id,
                    actor_person_id,target_person_id,source_tier,
                    semantic_schema,feature_manifest_json,
                    matched_rungs_json,selected_rung,semantic_class,
                    working_definition,status,review_flags_json,
                    source_manifest_json,source_manifest_sha256,
                    assessment_fingerprint,note,metadata_json,
                    created_at
                ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                """,
                (
                    assessment_id,
                    relation_id,
                    event_id,
                    resolved_actor,
                    resolved_target,
                    event["source_tier"],
                    R_ACTION_SEMANTIC_SOURCE_SCHEMA,
                    _json(feature_manifest),
                    _json(matched_rungs),
                    selected_rung,
                    semantic_class,
                    working_definition,
                    status,
                    _json(review_flags),
                    _json(source_manifest),
                    source_manifest_sha256,
                    assessment_fingerprint,
                    _clean(note, 8000),
                    _json(metadata),
                    now(),
                ),
            )
            self._audit(
                c,
                relation_id,
                "R_ACTION_LADDER_CLASSIFIED",
                "r_action_ladder",
                assessment_id,
                actor=actor,
                payload={
                    "schema": R_ACTION_LADDER_SCHEMA,
                    "event_id": event_id,
                    "selected_rung": selected_rung,
                    "status": status,
                    "source_tier": event["source_tier"],
                    "consent_inferred": False,
                    "formal_selection_mutated": False,
                    "directionality_inferred": False,
                },
            )
            row = c.execute(
                """
                SELECT * FROM r_action_ladder_assessments
                WHERE assessment_id=?
                """,
                (assessment_id,),
            ).fetchone()

        item = self._r_action_ladder_item(row)
        verification = (
            self.verify_r_action_ladder_assessment(
                assessment_id
            )
        )
        if not verification["ok"]:
            raise RuntimeError(
                R_ACTION_LADDER_ERROR
                + ": ladder readback verification failed"
            )
        item["verification"] = verification
        item["deduplicated"] = False
        return item

    def list_r_action_ladder_assessments(
        self,
        relation_id: str,
        *,
        event_id: str | None = None,
        limit: int = 200,
    ) -> list[dict[str, Any]]:
        relation_id = _clean(relation_id, 300)
        if not relation_id:
            raise ValueError(
                R_ACTION_LADDER_ERROR
                + ": relation_id is required"
            )
        with self.connect() as c:
            if c.execute(
                "SELECT 1 FROM relations WHERE relation_id=?",
                (relation_id,),
            ).fetchone() is None:
                raise KeyError(relation_id)
            where = ["relation_id=?"]
            args: list[Any] = [relation_id]
            if event_id:
                where.append("event_id=?")
                args.append(_clean(event_id, 300))
            args.append(max(1, min(1000, int(limit))))
            rows = c.execute(
                f"""
                SELECT * FROM r_action_ladder_assessments
                WHERE {" AND ".join(where)}
                ORDER BY created_at DESC
                LIMIT ?
                """,
                tuple(args),
            ).fetchall()
        return [
            self._r_action_ladder_item(row)
            for row in rows
        ]

    def verify_r_action_ladder_assessment(
        self,
        assessment_id: str,
    ) -> dict[str, Any]:
        assessment_id = _clean(assessment_id, 300)
        with self.connect() as c:
            row = c.execute(
                """
                SELECT * FROM r_action_ladder_assessments
                WHERE assessment_id=?
                """,
                (assessment_id,),
            ).fetchone()
        if row is None:
            return {
                "ok": False,
                "schema": R_ACTION_LADDER_SCHEMA,
                "errors": ["missing_r_action_ladder_assessment"],
            }
        item = self._r_action_ladder_item(row)
        errors: list[str] = []

        with self.connect() as c:
            event_row = c.execute(
                """
                SELECT * FROM evidence_events
                WHERE relation_id=? AND event_id=?
                """,
                (
                    item["relation_id"],
                    item["event_id"],
                ),
            ).fetchone()
        if event_row is None:
            return {
                "ok": False,
                "schema": R_ACTION_LADDER_SCHEMA,
                "assessment_id": assessment_id,
                "errors": ["r_action_source_event_missing"],
            }
        event = self._event(event_row)
        expected_source_manifest = (
            self._r_action_source_manifest(event)
        )
        (
            expected_matched_rungs,
            expected_selected_rung,
            expected_semantic_class,
            expected_working_definition,
            expected_status,
            expected_review_flags,
            expected_metadata,
        ) = self._r_action_ladder_projection(
            item["feature_manifest"]
        )
        expected_source_hash = (
            self._r_action_ladder_manifest_sha256(
                relation_id=item["relation_id"],
                event_id=item["event_id"],
                actor_person_id=item["actor_person_id"],
                target_person_id=item["target_person_id"],
                feature_manifest=item["feature_manifest"],
                source_manifest=expected_source_manifest,
                selected_rung=expected_selected_rung,
                status=expected_status,
            )
        )

        checks = (
            (
                item["semantic_schema"],
                R_ACTION_SEMANTIC_SOURCE_SCHEMA,
                "r_action_semantic_schema_mismatch",
            ),
            (
                item["source_tier"],
                event["source_tier"],
                "r_action_source_tier_mismatch",
            ),
            (
                item["matched_rungs"],
                expected_matched_rungs,
                "r_action_matched_rungs_mismatch",
            ),
            (
                item["selected_rung"],
                expected_selected_rung,
                "r_action_selected_rung_mismatch",
            ),
            (
                item["semantic_class"],
                expected_semantic_class,
                "r_action_semantic_class_mismatch",
            ),
            (
                item["working_definition"],
                expected_working_definition,
                "r_action_working_definition_mismatch",
            ),
            (
                item["status"],
                expected_status,
                "r_action_status_mismatch",
            ),
            (
                item["review_flags"],
                expected_review_flags,
                "r_action_review_flags_mismatch",
            ),
            (
                item["source_manifest"],
                expected_source_manifest,
                "r_action_source_manifest_mismatch",
            ),
            (
                item["metadata"],
                expected_metadata,
                "r_action_authority_boundary_mismatch",
            ),
            (
                item["source_manifest_sha256"],
                expected_source_hash,
                "r_action_source_manifest_hash_mismatch",
            ),
        )
        for actual, expected, error in checks:
            if actual != expected:
                errors.append(error)

        expected_fingerprint = (
            self._r_action_ladder_fingerprint(
                source_manifest_sha256=
                    expected_source_hash,
                matched_rungs=expected_matched_rungs,
                semantic_class=expected_semantic_class,
                working_definition=
                    expected_working_definition,
                review_flags=expected_review_flags,
                metadata=expected_metadata,
            )
        )
        if (
            item["assessment_fingerprint"]
            != expected_fingerprint
        ):
            errors.append(
                "r_action_assessment_fingerprint_mismatch"
            )

        return {
            "ok": not errors,
            "schema": R_ACTION_LADDER_SCHEMA,
            "owner": "ActionSensor/RLadder",
            "assessment_id": assessment_id,
            "relation_id": item["relation_id"],
            "event_id": item["event_id"],
            "selected_rung":
                item["selected_rung_code"],
            "status": item["status"],
            "errors": errors,
            "authority": {
                "action_rung_is_wall_magnitude": False,
                "action_rung_is_rc_mode": False,
                "action_rung_is_consent": False,
                "action_rung_is_relationship_state": False,
                "directionality_inferred_from_rung": False,
                "formal_selection_mutated": False,
                "source_evidence_mutated": False,
            },
        }

    @staticmethod
    def _s_action_ladder_item(
        row: sqlite3.Row,
    ) -> dict[str, Any]:
        item = dict(row)
        item["feature_manifest"] = _decode(
            item.pop("feature_manifest_json"),
            {},
        )
        item["matched_rungs"] = _decode(
            item.pop("matched_rungs_json"),
            [],
        )
        item["review_flags"] = _decode(
            item.pop("review_flags_json"),
            [],
        )
        item["source_manifest"] = _decode(
            item.pop("source_manifest_json"),
            {},
        )
        item["metadata"] = _decode(
            item.pop("metadata_json"),
            {},
        )
        item["schema"] = S_ACTION_LADDER_SCHEMA
        item["owner"] = "ActionSensor/SLadder"
        item["selected_rung_code"] = (
            "S" + str(item["selected_rung"])
            if item["selected_rung"] is not None
            else None
        )
        return item

    @staticmethod
    def _s_action_feature_manifest(
        features: dict[str, Any],
    ) -> dict[str, Any]:
        if not isinstance(features, dict):
            raise ValueError(
                S_ACTION_LADDER_ERROR
                + ": sexual_action_features must be an object"
            )
        control_keys = {
            "s_domain_loading_present",
            "dyadic_directedness_established",
        }
        unknown = sorted(
            set(str(key) for key in features)
            - S_ACTION_FEATURE_KEYS
            - control_keys
        )
        if unknown:
            raise ValueError(
                S_ACTION_LADDER_ERROR
                + ": unsupported sexual action feature(s): "
                + ",".join(unknown)
            )
        normalized: dict[str, Any] = {
            "s_domain_loading_present": None,
            "dyadic_directedness_established": None,
        }
        for key in control_keys:
            if key not in features:
                continue
            value = features[key]
            if not isinstance(value, bool):
                raise ValueError(
                    S_ACTION_LADDER_ERROR
                    + f": {key} must be boolean"
                )
            normalized[key] = value
        for key in sorted(S_ACTION_FEATURE_KEYS):
            value = features.get(key)
            if value is not None and not isinstance(value, bool):
                raise ValueError(
                    S_ACTION_LADDER_ERROR
                    + ": feature flags must be boolean"
                )
            normalized[key] = (
                bool(value) if value is not None else False
            )
        return normalized

    @staticmethod
    def _s_action_ladder_projection(
        feature_manifest: dict[str, Any],
    ) -> tuple[
        list[str],
        int | None,
        str | None,
        str | None,
        str,
        list[str],
        dict[str, Any],
    ]:
        matched_numbers = [
            rung
            for rung, spec in S_ACTION_LADDER.items()
            if rung > 0
            and feature_manifest.get(spec["feature_key"]) is True
        ]
        loading = feature_manifest.get(
            "s_domain_loading_present"
        )
        directed = feature_manifest.get(
            "dyadic_directedness_established"
        )
        if matched_numbers and loading is False:
            raise ValueError(
                S_ACTION_LADDER_ERROR
                + ": sexual feature flags conflict with "
                "s_domain_loading_present=false"
            )

        review_flags: list[str] = []
        matched_rungs = [
            "S" + str(value)
            for value in sorted(matched_numbers)
        ]
        high_dyadic_candidates = [
            value for value in matched_numbers if value >= 2
        ]
        if high_dyadic_candidates and directed is False:
            selected_rung = None
            semantic_class = None
            working_definition = None
            status = "CONTENT_ONLY_NO_DYADIC_RUNG"
            review_flags.append(
                "HIGH_S_CONTENT_WITHOUT_DYADIC_DIRECTEDNESS"
            )
        elif matched_numbers:
            selected_rung = max(matched_numbers)
            status = "CLASSIFIED"
            if selected_rung in {9, 10}:
                review_flags.append(
                    "S9_S10_DIFFERENTIATION_REVIEW_PRESSURE"
                )
            spec = S_ACTION_LADDER[selected_rung]
            semantic_class = str(spec["semantic_class"])
            working_definition = str(spec["definition"])
        elif loading is False:
            selected_rung = 0
            matched_rungs = ["S0"]
            status = "CLASSIFIED"
            spec = S_ACTION_LADDER[0]
            semantic_class = str(spec["semantic_class"])
            working_definition = str(spec["definition"])
        else:
            selected_rung = None
            semantic_class = None
            working_definition = None
            status = "UNKNOWN_NO_DATA"

        metadata = {
            "source_capability": "CAP-123",
            "source_contract_class": "EXPLICIT",
            "source_schema": S_ACTION_SEMANTIC_SOURCE_SCHEMA,
            "semantic_schema_status":
                "PROVISIONAL_RUN_ELIGIBLE_REVIEW_CONTROLLED",
            "work_type": "ENGINE",
            "owner": "ActionSensor/SLadder",
            "action_rung_is_wall_magnitude": False,
            "action_rung_is_rc_mode": False,
            "action_rung_is_consent": False,
            "action_rung_is_relationship_state": False,
            "s_content_is_s_dyadic": False,
            "high_s_content_without_directedness_promoted": False,
            "conversational_s1_s4_grants_physical_permission":
                False,
            "prior_physical_action_grants_current_consent": False,
            "general_preferences_grant_dyadic_consent": False,
            "severe_intoxication_boundary_can_be_overridden_by_rung":
                False,
            "action_frontier_is_consent_frontier": False,
            "rung_meanings_auto_rewritten": False,
            "threshold_values_are_semantics": False,
            "threshold_calibration_performed": False,
            "initiator_inferred_from_rung": False,
            "driver_inferred_from_rung": False,
            "receive_inferred_from_rung": False,
            "reciprocity_inferred_from_rung": False,
            "sustain_inferred_from_rung": False,
            "reinitiation_inferred_from_rung": False,
            "escalation_inferred_from_rung": False,
            "consent_inferred_from_rung": False,
            "gate_state_mutated": False,
            "wall_state_mutated": False,
            "formal_selection_mutated": False,
            "relationship_state_mutated": False,
            "source_evidence_mutated": False,
            "live_lane_mutated": False,
            "historical_lane_mutated": False,
        }
        return (
            matched_rungs,
            selected_rung,
            semantic_class,
            working_definition,
            status,
            review_flags,
            metadata,
        )

    @staticmethod
    def _s_action_source_manifest(
        event: dict[str, Any],
    ) -> dict[str, Any]:
        return {
            "event_id": event["event_id"],
            "source_kind": event["source_kind"],
            "source_ref": event["source_ref"],
            "source_revision_id":
                event["source_revision_id"],
            "evidence_unit_id":
                event["evidence_unit_id"],
            "event_origin": event["event_origin"],
            "source_tier": event["source_tier"],
            "runtime_eligible":
                bool(event["runtime_eligible"]),
            "event_time": event["event_time"],
            "available_to_engine_at":
                event["available_to_engine_at"],
            "ingested_at": event["ingested_at"],
        }

    @staticmethod
    def _s_action_ladder_manifest_sha256(
        *,
        relation_id: str,
        event_id: str,
        actor_person_id: str | None,
        target_person_id: str | None,
        feature_manifest: dict[str, Any],
        source_manifest: dict[str, Any],
        selected_rung: int | None,
        status: str,
    ) -> str:
        return hashlib.sha256(
            _json(
                {
                    "relation_id": relation_id,
                    "event_id": event_id,
                    "actor_person_id": actor_person_id,
                    "target_person_id": target_person_id,
                    "semantic_schema":
                        S_ACTION_SEMANTIC_SOURCE_SCHEMA,
                    "feature_manifest": feature_manifest,
                    "source_manifest": source_manifest,
                    "selected_rung": selected_rung,
                    "status": status,
                }
            ).encode("utf-8")
        ).hexdigest()

    @staticmethod
    def _s_action_ladder_fingerprint(
        *,
        source_manifest_sha256: str,
        matched_rungs: list[str],
        semantic_class: str | None,
        working_definition: str | None,
        review_flags: list[str],
        metadata: dict[str, Any],
    ) -> str:
        return hashlib.sha256(
            _json(
                {
                    "source_manifest_sha256":
                        source_manifest_sha256,
                    "matched_rungs": matched_rungs,
                    "semantic_class": semantic_class,
                    "working_definition": working_definition,
                    "review_flags": review_flags,
                    "metadata": metadata,
                }
            ).encode("utf-8")
        ).hexdigest()

    def classify_s_action_ladder(
        self,
        *,
        relation_id: str,
        event_id: str,
        sexual_action_features: dict[str, Any],
        actor_person_id: str | None = None,
        target_person_id: str | None = None,
        note: str = "",
        actor: str = "system",
    ) -> dict[str, Any]:
        relation_id = _clean(relation_id, 300)
        event_id = _clean(event_id, 300)
        if not relation_id or not event_id:
            raise ValueError(
                S_ACTION_LADDER_ERROR
                + ": relation_id and event_id are required"
            )
        feature_manifest = self._s_action_feature_manifest(
            sexual_action_features
        )
        (
            matched_rungs,
            selected_rung,
            semantic_class,
            working_definition,
            status,
            review_flags,
            metadata,
        ) = self._s_action_ladder_projection(
            feature_manifest
        )

        with self.connect() as c:
            row = c.execute(
                """
                SELECT * FROM evidence_events
                WHERE relation_id=? AND event_id=?
                """,
                (relation_id, event_id),
            ).fetchone()
        if row is None:
            raise KeyError(event_id)
        event = self._event(row)
        resolved_actor = (
            _clean(actor_person_id, 300)
            or event.get("actor_person_id")
            or None
        )
        resolved_target = (
            _clean(target_person_id, 300)
            or event.get("target_person_id")
            or None
        )
        source_manifest = self._s_action_source_manifest(event)
        source_manifest_sha256 = (
            self._s_action_ladder_manifest_sha256(
                relation_id=relation_id,
                event_id=event_id,
                actor_person_id=resolved_actor,
                target_person_id=resolved_target,
                feature_manifest=feature_manifest,
                source_manifest=source_manifest,
                selected_rung=selected_rung,
                status=status,
            )
        )
        assessment_fingerprint = (
            self._s_action_ladder_fingerprint(
                source_manifest_sha256=
                    source_manifest_sha256,
                matched_rungs=matched_rungs,
                semantic_class=semantic_class,
                working_definition=working_definition,
                review_flags=review_flags,
                metadata=metadata,
            )
        )

        with self.connect() as c:
            rows = c.execute(
                """
                SELECT * FROM s_action_ladder_assessments
                WHERE assessment_fingerprint=?
                ORDER BY created_at ASC
                """,
                (assessment_fingerprint,),
            ).fetchall()
        for row in rows:
            item = self._s_action_ladder_item(row)
            verification = (
                self.verify_s_action_ladder_assessment(
                    item["assessment_id"]
                )
            )
            if not verification["ok"]:
                raise RuntimeError(
                    S_ACTION_LADDER_ERROR
                    + ": existing ladder readback verification failed"
                )
            item["verification"] = verification
            item["deduplicated"] = True
            return item

        assessment_id = (
            "rel-s-ladder-" + uuid.uuid4().hex
        )
        with self.connect() as c:
            c.execute(
                """
                INSERT INTO s_action_ladder_assessments(
                    assessment_id,relation_id,event_id,
                    actor_person_id,target_person_id,source_tier,
                    semantic_schema,feature_manifest_json,
                    matched_rungs_json,selected_rung,semantic_class,
                    working_definition,status,review_flags_json,
                    source_manifest_json,source_manifest_sha256,
                    assessment_fingerprint,note,metadata_json,
                    created_at
                ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                """,
                (
                    assessment_id,
                    relation_id,
                    event_id,
                    resolved_actor,
                    resolved_target,
                    event["source_tier"],
                    S_ACTION_SEMANTIC_SOURCE_SCHEMA,
                    _json(feature_manifest),
                    _json(matched_rungs),
                    selected_rung,
                    semantic_class,
                    working_definition,
                    status,
                    _json(review_flags),
                    _json(source_manifest),
                    source_manifest_sha256,
                    assessment_fingerprint,
                    _clean(note, 8000),
                    _json(metadata),
                    now(),
                ),
            )
            self._audit(
                c,
                relation_id,
                "S_ACTION_LADDER_CLASSIFIED",
                "s_action_ladder",
                assessment_id,
                actor=actor,
                payload={
                    "schema": S_ACTION_LADDER_SCHEMA,
                    "event_id": event_id,
                    "selected_rung": selected_rung,
                    "status": status,
                    "source_tier": event["source_tier"],
                    "consent_inferred": False,
                    "directionality_inferred": False,
                    "high_s_content_promoted_without_directedness":
                        False,
                },
            )
            row = c.execute(
                """
                SELECT * FROM s_action_ladder_assessments
                WHERE assessment_id=?
                """,
                (assessment_id,),
            ).fetchone()

        item = self._s_action_ladder_item(row)
        verification = (
            self.verify_s_action_ladder_assessment(
                assessment_id
            )
        )
        if not verification["ok"]:
            raise RuntimeError(
                S_ACTION_LADDER_ERROR
                + ": ladder readback verification failed"
            )
        item["verification"] = verification
        item["deduplicated"] = False
        return item

    def list_s_action_ladder_assessments(
        self,
        relation_id: str,
        *,
        event_id: str | None = None,
        limit: int = 200,
    ) -> list[dict[str, Any]]:
        relation_id = _clean(relation_id, 300)
        if not relation_id:
            raise ValueError(
                S_ACTION_LADDER_ERROR
                + ": relation_id is required"
            )
        with self.connect() as c:
            if c.execute(
                "SELECT 1 FROM relations WHERE relation_id=?",
                (relation_id,),
            ).fetchone() is None:
                raise KeyError(relation_id)
            where = ["relation_id=?"]
            args: list[Any] = [relation_id]
            if event_id:
                where.append("event_id=?")
                args.append(_clean(event_id, 300))
            args.append(max(1, min(1000, int(limit))))
            rows = c.execute(
                f"""
                SELECT * FROM s_action_ladder_assessments
                WHERE {" AND ".join(where)}
                ORDER BY created_at DESC
                LIMIT ?
                """,
                tuple(args),
            ).fetchall()
        return [
            self._s_action_ladder_item(row)
            for row in rows
        ]

    def verify_s_action_ladder_assessment(
        self,
        assessment_id: str,
    ) -> dict[str, Any]:
        assessment_id = _clean(assessment_id, 300)
        with self.connect() as c:
            row = c.execute(
                """
                SELECT * FROM s_action_ladder_assessments
                WHERE assessment_id=?
                """,
                (assessment_id,),
            ).fetchone()
        if row is None:
            return {
                "ok": False,
                "schema": S_ACTION_LADDER_SCHEMA,
                "errors": ["missing_s_action_ladder_assessment"],
            }
        item = self._s_action_ladder_item(row)
        errors: list[str] = []

        with self.connect() as c:
            event_row = c.execute(
                """
                SELECT * FROM evidence_events
                WHERE relation_id=? AND event_id=?
                """,
                (
                    item["relation_id"],
                    item["event_id"],
                ),
            ).fetchone()
        if event_row is None:
            return {
                "ok": False,
                "schema": S_ACTION_LADDER_SCHEMA,
                "assessment_id": assessment_id,
                "errors": ["s_action_source_event_missing"],
            }
        event = self._event(event_row)
        expected_source_manifest = (
            self._s_action_source_manifest(event)
        )
        (
            expected_matched_rungs,
            expected_selected_rung,
            expected_semantic_class,
            expected_working_definition,
            expected_status,
            expected_review_flags,
            expected_metadata,
        ) = self._s_action_ladder_projection(
            item["feature_manifest"]
        )
        expected_source_hash = (
            self._s_action_ladder_manifest_sha256(
                relation_id=item["relation_id"],
                event_id=item["event_id"],
                actor_person_id=item["actor_person_id"],
                target_person_id=item["target_person_id"],
                feature_manifest=item["feature_manifest"],
                source_manifest=expected_source_manifest,
                selected_rung=expected_selected_rung,
                status=expected_status,
            )
        )

        checks = (
            (
                item["semantic_schema"],
                S_ACTION_SEMANTIC_SOURCE_SCHEMA,
                "s_action_semantic_schema_mismatch",
            ),
            (
                item["source_tier"],
                event["source_tier"],
                "s_action_source_tier_mismatch",
            ),
            (
                item["matched_rungs"],
                expected_matched_rungs,
                "s_action_matched_rungs_mismatch",
            ),
            (
                item["selected_rung"],
                expected_selected_rung,
                "s_action_selected_rung_mismatch",
            ),
            (
                item["semantic_class"],
                expected_semantic_class,
                "s_action_semantic_class_mismatch",
            ),
            (
                item["working_definition"],
                expected_working_definition,
                "s_action_working_definition_mismatch",
            ),
            (
                item["status"],
                expected_status,
                "s_action_status_mismatch",
            ),
            (
                item["review_flags"],
                expected_review_flags,
                "s_action_review_flags_mismatch",
            ),
            (
                item["source_manifest"],
                expected_source_manifest,
                "s_action_source_manifest_mismatch",
            ),
            (
                item["metadata"],
                expected_metadata,
                "s_action_authority_boundary_mismatch",
            ),
            (
                item["source_manifest_sha256"],
                expected_source_hash,
                "s_action_source_manifest_hash_mismatch",
            ),
        )
        for actual, expected, error in checks:
            if actual != expected:
                errors.append(error)

        expected_fingerprint = (
            self._s_action_ladder_fingerprint(
                source_manifest_sha256=
                    expected_source_hash,
                matched_rungs=expected_matched_rungs,
                semantic_class=expected_semantic_class,
                working_definition=
                    expected_working_definition,
                review_flags=expected_review_flags,
                metadata=expected_metadata,
            )
        )
        if (
            item["assessment_fingerprint"]
            != expected_fingerprint
        ):
            errors.append(
                "s_action_assessment_fingerprint_mismatch"
            )

        return {
            "ok": not errors,
            "schema": S_ACTION_LADDER_SCHEMA,
            "owner": "ActionSensor/SLadder",
            "assessment_id": assessment_id,
            "relation_id": item["relation_id"],
            "event_id": item["event_id"],
            "selected_rung":
                item["selected_rung_code"],
            "status": item["status"],
            "errors": errors,
            "authority": {
                "action_rung_is_consent": False,
                "s_content_is_s_dyadic": False,
                "directionality_inferred_from_rung": False,
                "gate_state_mutated": False,
                "wall_state_mutated": False,
                "source_evidence_mutated": False,
            },
        }

    @staticmethod
    def _initiator_classification_item(
        row: sqlite3.Row,
    ) -> dict[str, Any]:
        item = dict(row)
        item["sequence_event_ids"] = _decode(
            item.pop("sequence_event_ids_json"),
            [],
        )
        item["sequence_manifest"] = _decode(
            item.pop("sequence_manifest_json"),
            [],
        )
        item["source_controlled"] = _decode(
            item.pop("source_controlled_json"),
            {},
        )
        item["metadata"] = _decode(
            item.pop("metadata_json"),
            {},
        )
        item["schema"] = INITIATOR_CLASSIFICATION_SCHEMA
        item["owner"] = "ActionSensor/Directionality"
        return item

    @staticmethod
    def _initiator_source_tier(
        sequence_manifest: list[dict[str, Any]],
    ) -> str:
        rank = {"tier1": 1, "tier2": 2, "tier3": 3}
        tiers = [
            str(item.get("source_tier") or "").lower()
            for item in sequence_manifest
        ]
        if not tiers or any(tier not in rank for tier in tiers):
            return "unknown"
        return max(tiers, key=lambda tier: rank[tier])

    @staticmethod
    def _initiator_source_manifest_sha256(
        *,
        relation_id: str,
        sequence_event_ids: list[str],
        sequence_manifest: list[dict[str, Any]],
        source_controlled: dict[str, Any],
        classification: str,
        initiation_mode: str,
        initiator_person_id: str | None,
        status: str,
    ) -> str:
        return hashlib.sha256(
            _json(
                {
                    "relation_id": relation_id,
                    "sequence_event_ids": sequence_event_ids,
                    "sequence_manifest": sequence_manifest,
                    "source_controlled": source_controlled,
                    "classification": classification,
                    "initiation_mode": initiation_mode,
                    "initiator_person_id": initiator_person_id,
                    "status": status,
                }
            ).encode("utf-8")
        ).hexdigest()

    @staticmethod
    def _initiator_classification_fingerprint(
        *,
        source_manifest_sha256: str,
        source_tier: str,
        first_actor_person_id: str | None,
        metadata: dict[str, Any],
    ) -> str:
        return hashlib.sha256(
            _json(
                {
                    "source_manifest_sha256":
                        source_manifest_sha256,
                    "source_tier": source_tier,
                    "first_actor_person_id":
                        first_actor_person_id,
                    "metadata": metadata,
                }
            ).encode("utf-8")
        ).hexdigest()

    def _initiator_projection(
        self,
        *,
        relation_id: str,
        sequence_event_ids: list[str],
        source_controlled: dict[str, Any],
    ) -> tuple[
        list[dict[str, Any]],
        str,
        str | None,
        str | None,
        str,
        str,
        str,
        dict[str, Any],
    ]:
        relation = self.get_relation(relation_id)
        participants = {
            str(relation["person_a_id"]),
            str(relation["person_b_id"]),
        }
        if not isinstance(sequence_event_ids, list) or not sequence_event_ids:
            raise ValueError(
                INITIATOR_CLASSIFICATION_ERROR
                + ": actor_sequence must contain at least one event id"
            )
        cleaned_ids = [
            _clean(value, 300)
            for value in sequence_event_ids
        ]
        if any(not value for value in cleaned_ids):
            raise ValueError(
                INITIATOR_CLASSIFICATION_ERROR
                + ": actor_sequence event ids must be non-empty"
            )
        if len(set(cleaned_ids)) != len(cleaned_ids):
            raise ValueError(
                INITIATOR_CLASSIFICATION_ERROR
                + ": actor_sequence cannot repeat an event"
            )

        sequence_manifest: list[dict[str, Any]] = []
        with self.connect() as c:
            for ordinal, event_id in enumerate(cleaned_ids):
                row = c.execute(
                    """
                    SELECT * FROM evidence_events
                    WHERE relation_id=? AND event_id=?
                    """,
                    (relation_id, event_id),
                ).fetchone()
                if row is None:
                    raise KeyError(event_id)
                event = self._event(row)
                sequence_manifest.append(
                    {
                        "ordinal": ordinal,
                        "event_id": event["event_id"],
                        "actor_person_id":
                            event.get("actor_person_id"),
                        "target_person_id":
                            event.get("target_person_id"),
                        "event_time": event["event_time"],
                        "available_to_engine_at":
                            event["available_to_engine_at"],
                        "ingested_at": event["ingested_at"],
                        "source_kind": event["source_kind"],
                        "source_ref": event["source_ref"],
                        "source_revision_id":
                            event["source_revision_id"],
                        "evidence_unit_id":
                            event["evidence_unit_id"],
                        "event_origin": event["event_origin"],
                        "source_tier": event["source_tier"],
                        "runtime_eligible":
                            bool(event["runtime_eligible"]),
                    }
                )

        first_actor = (
            _clean(
                sequence_manifest[0].get("actor_person_id"),
                300,
            )
            or None
        )
        source_controlled = dict(source_controlled or {})
        allowed = {"mode", "person_id", "basis"}
        unknown = sorted(set(source_controlled) - allowed)
        if unknown:
            raise ValueError(
                INITIATOR_CLASSIFICATION_ERROR
                + ": unsupported source-controlled field(s): "
                + ",".join(unknown)
            )
        mode = _clean(
            source_controlled.get("mode"),
            80,
        ).upper()
        explicit_person = (
            _clean(source_controlled.get("person_id"), 300)
            or None
        )
        basis = _clean(
            source_controlled.get("basis"),
            2000,
        )
        if mode and mode not in {
            "PERSON",
            "MUTUAL_CO_EMERGENT",
        }:
            raise ValueError(
                INITIATOR_CLASSIFICATION_ERROR
                + ": source-controlled mode must be "
                "PERSON or MUTUAL_CO_EMERGENT"
            )
        if mode and not basis:
            raise ValueError(
                INITIATOR_CLASSIFICATION_ERROR
                + ": source-controlled directionality requires basis"
            )
        if mode == "PERSON":
            if not explicit_person:
                raise ValueError(
                    INITIATOR_CLASSIFICATION_ERROR
                    + ": PERSON mode requires person_id"
                )
            if explicit_person not in participants:
                raise ValueError(
                    INITIATOR_CLASSIFICATION_ERROR
                    + ": source-controlled initiator is not a relation participant"
                )
        elif explicit_person:
            raise ValueError(
                INITIATOR_CLASSIFICATION_ERROR
                + ": person_id is only valid for PERSON mode"
            )

        if mode == "MUTUAL_CO_EMERGENT":
            initiator_person_id = None
            initiation_mode = "MUTUAL_CO_EMERGENT"
            classification = "MUTUAL_CO_EMERGENT_INITIATION"
            status = "CLASSIFIED_SOURCE_CONTROLLED"
        elif mode == "PERSON":
            if (
                first_actor is not None
                and first_actor in participants
                and first_actor != explicit_person
            ):
                initiator_person_id = None
                initiation_mode = "UNKNOWN"
                classification = "CONFLICTING_INITIATOR_EVIDENCE"
                status = "UNKNOWN_CONFLICT"
            else:
                initiator_person_id = explicit_person
                initiation_mode = "PERSON"
                classification = "PERSON_INITIATED"
                status = "CLASSIFIED_SOURCE_CONTROLLED"
        elif first_actor in participants:
            initiator_person_id = first_actor
            initiation_mode = "PERSON"
            classification = "PERSON_INITIATED"
            status = "CLASSIFIED_FROM_SEQUENCE"
        else:
            initiator_person_id = None
            initiation_mode = "UNKNOWN"
            classification = "UNKNOWN_INITIATOR"
            status = "UNKNOWN_NO_DATA"

        source_tier = self._initiator_source_tier(
            sequence_manifest
        )
        metadata = {
            "source_capability": "CAP-124",
            "source_contract_class": "EXPLICIT",
            "source_cluster": "C07; Action Sensor",
            "work_type": "ENGINE",
            "owner": "ActionSensor/Directionality",
            "chronology_preserved": True,
            "actor_sequence_reordered": False,
            "highest_rung_used_to_infer_initiator": False,
            "rung_used_to_infer_initiator": False,
            "driver_used_to_infer_initiator": False,
            "response_used_to_infer_initiator": False,
            "reciprocity_used_to_infer_initiator": False,
            "sustain_used_to_infer_initiator": False,
            "later_autonomous_contribution_rewrites_initiator":
                False,
            "mutual_initiation_inferred_from_participation":
                False,
            "mutual_requires_source_controlled_support": True,
            "directionality_is_independent_of_rung": True,
            "driver_is_independent_of_initiator": True,
            "receive_is_independent_of_initiator": True,
            "formal_selection_inferred": False,
            "consent_inferred": False,
            "wall_state_mutated": False,
            "relationship_state_mutated": False,
            "source_evidence_mutated": False,
            "live_lane_mutated": False,
            "historical_lane_mutated": False,
        }
        normalized_source_controlled = {
            "mode": mode or None,
            "person_id": explicit_person,
            "basis": basis or None,
        }
        return (
            sequence_manifest,
            source_tier,
            first_actor,
            initiator_person_id,
            initiation_mode,
            classification,
            status,
            {
                "metadata": metadata,
                "source_controlled":
                    normalized_source_controlled,
            },
        )

    def classify_initiator(
        self,
        *,
        relation_id: str,
        actor_sequence: list[str],
        source_controlled: dict[str, Any] | None = None,
        note: str = "",
        actor: str = "system",
    ) -> dict[str, Any]:
        require_no_personal_expressive_high_r_initiation(provenance=source_controlled)
        require_no_personal_rc_initiation(provenance=source_controlled)
        relation_id = _clean(relation_id, 300)
        if not relation_id:
            raise ValueError(
                INITIATOR_CLASSIFICATION_ERROR
                + ": relation_id is required"
            )
        if not isinstance(actor_sequence, list):
            raise ValueError(
                INITIATOR_CLASSIFICATION_ERROR
                + ": actor_sequence must be a list of event ids"
            )
        if (
            source_controlled is not None
            and not isinstance(source_controlled, dict)
        ):
            raise ValueError(
                INITIATOR_CLASSIFICATION_ERROR
                + ": source_controlled must be an object"
            )
        cleaned_ids = [
            _clean(value, 300)
            for value in actor_sequence
        ]
        (
            sequence_manifest,
            source_tier,
            first_actor,
            initiator_person_id,
            initiation_mode,
            classification,
            status,
            projection,
        ) = self._initiator_projection(
            relation_id=relation_id,
            sequence_event_ids=cleaned_ids,
            source_controlled=source_controlled or {},
        )
        metadata = projection["metadata"]
        normalized_source_controlled = (
            projection["source_controlled"]
        )
        source_manifest_sha256 = (
            self._initiator_source_manifest_sha256(
                relation_id=relation_id,
                sequence_event_ids=cleaned_ids,
                sequence_manifest=sequence_manifest,
                source_controlled=
                    normalized_source_controlled,
                classification=classification,
                initiation_mode=initiation_mode,
                initiator_person_id=initiator_person_id,
                status=status,
            )
        )
        fingerprint = (
            self._initiator_classification_fingerprint(
                source_manifest_sha256=
                    source_manifest_sha256,
                source_tier=source_tier,
                first_actor_person_id=first_actor,
                metadata=metadata,
            )
        )

        with self.connect() as c:
            rows = c.execute(
                """
                SELECT * FROM action_initiator_classifications
                WHERE classification_fingerprint=?
                ORDER BY created_at ASC
                """,
                (fingerprint,),
            ).fetchall()
        for row in rows:
            item = self._initiator_classification_item(row)
            verification = (
                self.verify_initiator_classification(
                    item["classification_id"]
                )
            )
            if not verification["ok"]:
                raise RuntimeError(
                    INITIATOR_CLASSIFICATION_ERROR
                    + ": existing initiator readback verification failed"
                )
            item["verification"] = verification
            item["deduplicated"] = True
            return item

        classification_id = (
            "rel-initiator-" + uuid.uuid4().hex
        )
        with self.connect() as c:
            c.execute(
                """
                INSERT INTO action_initiator_classifications(
                    classification_id,relation_id,
                    sequence_event_ids_json,sequence_manifest_json,
                    source_tier,first_actor_person_id,
                    initiator_person_id,initiation_mode,
                    classification,status,source_controlled_json,
                    source_manifest_sha256,
                    classification_fingerprint,note,
                    metadata_json,created_at
                ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                """,
                (
                    classification_id,
                    relation_id,
                    _json(cleaned_ids),
                    _json(sequence_manifest),
                    source_tier,
                    first_actor,
                    initiator_person_id,
                    initiation_mode,
                    classification,
                    status,
                    _json(normalized_source_controlled),
                    source_manifest_sha256,
                    fingerprint,
                    _clean(note, 8000),
                    _json(metadata),
                    now(),
                ),
            )
            self._audit(
                c,
                relation_id,
                "INITIATOR_CLASSIFIED",
                "action_directionality",
                classification_id,
                actor=actor,
                payload={
                    "schema":
                        INITIATOR_CLASSIFICATION_SCHEMA,
                    "sequence_event_ids": cleaned_ids,
                    "classification": classification,
                    "status": status,
                    "initiator_person_id":
                        initiator_person_id,
                    "initiation_mode": initiation_mode,
                    "source_tier": source_tier,
                    "driver_inferred": False,
                    "reciprocity_inferred": False,
                    "formal_selection_inferred": False,
                    "consent_inferred": False,
                },
            )
            row = c.execute(
                """
                SELECT * FROM action_initiator_classifications
                WHERE classification_id=?
                """,
                (classification_id,),
            ).fetchone()

        item = self._initiator_classification_item(row)
        verification = self.verify_initiator_classification(
            classification_id
        )
        if not verification["ok"]:
            raise RuntimeError(
                INITIATOR_CLASSIFICATION_ERROR
                + ": initiator readback verification failed"
            )
        item["verification"] = verification
        item["deduplicated"] = False
        return item

    def list_initiator_classifications(
        self,
        relation_id: str,
        *,
        limit: int = 200,
    ) -> list[dict[str, Any]]:
        relation_id = _clean(relation_id, 300)
        self.get_relation(relation_id)
        with self.connect() as c:
            rows = c.execute(
                """
                SELECT * FROM action_initiator_classifications
                WHERE relation_id=?
                ORDER BY created_at DESC
                LIMIT ?
                """,
                (
                    relation_id,
                    max(1, min(1000, int(limit))),
                ),
            ).fetchall()
        return [
            self._initiator_classification_item(row)
            for row in rows
        ]

    def verify_initiator_classification(
        self,
        classification_id: str,
    ) -> dict[str, Any]:
        classification_id = _clean(
            classification_id,
            300,
        )
        with self.connect() as c:
            row = c.execute(
                """
                SELECT * FROM action_initiator_classifications
                WHERE classification_id=?
                """,
                (classification_id,),
            ).fetchone()
        if row is None:
            return {
                "ok": False,
                "schema": INITIATOR_CLASSIFICATION_SCHEMA,
                "errors": ["missing_initiator_classification"],
            }
        item = self._initiator_classification_item(row)
        errors: list[str] = []

        (
            expected_sequence_manifest,
            expected_source_tier,
            expected_first_actor,
            expected_initiator,
            expected_mode,
            expected_classification,
            expected_status,
            expected_projection,
        ) = self._initiator_projection(
            relation_id=item["relation_id"],
            sequence_event_ids=item["sequence_event_ids"],
            source_controlled=item["source_controlled"],
        )
        expected_metadata = expected_projection["metadata"]
        expected_source_controlled = (
            expected_projection["source_controlled"]
        )
        expected_hash = (
            self._initiator_source_manifest_sha256(
                relation_id=item["relation_id"],
                sequence_event_ids=item["sequence_event_ids"],
                sequence_manifest=expected_sequence_manifest,
                source_controlled=
                    expected_source_controlled,
                classification=expected_classification,
                initiation_mode=expected_mode,
                initiator_person_id=expected_initiator,
                status=expected_status,
            )
        )
        checks = (
            (
                item["sequence_manifest"],
                expected_sequence_manifest,
                "initiator_sequence_manifest_mismatch",
            ),
            (
                item["source_tier"],
                expected_source_tier,
                "initiator_source_tier_mismatch",
            ),
            (
                item["first_actor_person_id"],
                expected_first_actor,
                "initiator_first_actor_mismatch",
            ),
            (
                item["initiator_person_id"],
                expected_initiator,
                "initiator_person_mismatch",
            ),
            (
                item["initiation_mode"],
                expected_mode,
                "initiator_mode_mismatch",
            ),
            (
                item["classification"],
                expected_classification,
                "initiator_classification_mismatch",
            ),
            (
                item["status"],
                expected_status,
                "initiator_status_mismatch",
            ),
            (
                item["source_controlled"],
                expected_source_controlled,
                "initiator_source_controlled_mismatch",
            ),
            (
                item["metadata"],
                expected_metadata,
                "initiator_authority_boundary_mismatch",
            ),
            (
                item["source_manifest_sha256"],
                expected_hash,
                "initiator_source_manifest_hash_mismatch",
            ),
        )
        for actual, expected, error in checks:
            if actual != expected:
                errors.append(error)

        expected_fingerprint = (
            self._initiator_classification_fingerprint(
                source_manifest_sha256=expected_hash,
                source_tier=expected_source_tier,
                first_actor_person_id=expected_first_actor,
                metadata=expected_metadata,
            )
        )
        if (
            item["classification_fingerprint"]
            != expected_fingerprint
        ):
            errors.append(
                "initiator_classification_fingerprint_mismatch"
            )

        return {
            "ok": not errors,
            "schema": INITIATOR_CLASSIFICATION_SCHEMA,
            "owner": "ActionSensor/Directionality",
            "classification_id": classification_id,
            "relation_id": item["relation_id"],
            "classification": item["classification"],
            "status": item["status"],
            "initiation_mode": item["initiation_mode"],
            "initiator_person_id":
                item["initiator_person_id"],
            "errors": errors,
            "authority": {
                "directionality_is_independent_of_rung":
                    True,
                "driver_is_independent_of_initiator":
                    True,
                "mutual_inferred_from_participation":
                    False,
                "formal_selection_inferred": False,
                "consent_inferred": False,
                "source_evidence_mutated": False,
            },
        }

    @staticmethod
    def _reciprocity_classification_item(
        row: sqlite3.Row,
    ) -> dict[str, Any]:
        item = dict(row)
        item["feature_manifest"] = _decode(
            item.pop("feature_manifest_json"),
            {},
        )
        item["matched_levels"] = _decode(
            item.pop("matched_levels_json"),
            [],
        )
        item["source_manifest"] = _decode(
            item.pop("source_manifest_json"),
            {},
        )
        item["metadata"] = _decode(
            item.pop("metadata_json"),
            {},
        )
        item["schema"] = RECIPROCITY_CLASSIFICATION_SCHEMA
        item["owner"] = "ActionSensor/Directionality"
        item["reciprocity_code"] = (
            "RC" + str(item["reciprocity_level"])
            if item["reciprocity_level"] is not None
            else None
        )
        return item

    @staticmethod
    def _reciprocity_feature_manifest(
        features: dict[str, Any],
    ) -> dict[str, Any]:
        if not isinstance(features, dict):
            raise ValueError(
                RECIPROCITY_CLASSIFICATION_ERROR
                + ": response_semantics must be an object"
            )
        allowed = RECIPROCITY_FEATURE_KEYS | {
            "response_occurred"
        }
        unknown = sorted(
            set(str(key) for key in features) - allowed
        )
        if unknown:
            raise ValueError(
                RECIPROCITY_CLASSIFICATION_ERROR
                + ": unsupported response semantic(s): "
                + ",".join(unknown)
            )
        normalized: dict[str, Any] = {
            "response_occurred": None,
        }
        if "response_occurred" in features:
            value = features["response_occurred"]
            if not isinstance(value, bool):
                raise ValueError(
                    RECIPROCITY_CLASSIFICATION_ERROR
                    + ": response_occurred must be boolean"
                )
            normalized["response_occurred"] = value
        for key in sorted(RECIPROCITY_FEATURE_KEYS):
            value = features.get(key)
            if value is not None and not isinstance(value, bool):
                raise ValueError(
                    RECIPROCITY_CLASSIFICATION_ERROR
                    + ": response semantic flags must be boolean"
                )
            normalized[key] = (
                bool(value) if value is not None else False
            )
        return normalized

    @staticmethod
    def _reciprocity_event_manifest(
        event: dict[str, Any],
    ) -> dict[str, Any]:
        return {
            "event_id": event["event_id"],
            "actor_person_id":
                event.get("actor_person_id"),
            "target_person_id":
                event.get("target_person_id"),
            "event_time": event["event_time"],
            "available_to_engine_at":
                event["available_to_engine_at"],
            "ingested_at": event["ingested_at"],
            "source_kind": event["source_kind"],
            "source_ref": event["source_ref"],
            "source_revision_id":
                event["source_revision_id"],
            "evidence_unit_id":
                event["evidence_unit_id"],
            "event_origin": event["event_origin"],
            "source_tier": event["source_tier"],
            "runtime_eligible":
                bool(event["runtime_eligible"]),
        }

    @staticmethod
    def _reciprocity_source_tier(
        events: list[dict[str, Any]],
    ) -> str:
        rank = {"tier1": 1, "tier2": 2, "tier3": 3}
        tiers = [
            str(event.get("source_tier") or "").lower()
            for event in events
        ]
        if not tiers or any(tier not in rank for tier in tiers):
            return "unknown"
        return max(tiers, key=lambda tier: rank[tier])

    @staticmethod
    def _reciprocity_projection(
        *,
        feature_manifest: dict[str, Any],
        probe_actor_person_id: str | None,
        response_actor_person_id: str | None,
        response_event_present: bool,
    ) -> tuple[
        list[str],
        int | None,
        str | None,
        str,
        dict[str, Any],
    ]:
        matched_numbers = [
            level
            for level, spec in RECIPROCITY_LADDER.items()
            if level > 0
            and feature_manifest.get(spec["feature_key"]) is True
        ]
        matched_levels = [
            "RC" + str(level)
            for level in sorted(matched_numbers)
        ]
        response_occurred = feature_manifest.get(
            "response_occurred"
        )
        actor_conflict = bool(
            response_event_present
            and probe_actor_person_id
            and response_actor_person_id
            and probe_actor_person_id == response_actor_person_id
        )
        semantic_conflict = bool(
            response_occurred is False
            and (response_event_present or matched_numbers)
        )

        if matched_numbers and not response_event_present:
            raise ValueError(
                RECIPROCITY_CLASSIFICATION_ERROR
                + ": positive reciprocity semantics require response_event_id"
            )

        if actor_conflict or semantic_conflict:
            reciprocity_level = None
            semantic_class = None
            status = "UNKNOWN_CONFLICT"
        elif matched_numbers:
            reciprocity_level = max(matched_numbers)
            semantic_class = str(
                RECIPROCITY_LADDER[
                    reciprocity_level
                ]["semantic_class"]
            )
            status = "CLASSIFIED"
        elif response_occurred is False:
            reciprocity_level = 0
            matched_levels = ["RC0"]
            semantic_class = str(
                RECIPROCITY_LADDER[0]["semantic_class"]
            )
            status = "CLASSIFIED"
        elif response_event_present:
            reciprocity_level = None
            semantic_class = None
            status = (
                "RESPONSE_OBSERVED_RECIPROCITY_UNRESOLVED"
            )
        else:
            reciprocity_level = None
            semantic_class = None
            status = "UNKNOWN_NO_DATA"

        metadata = {
            "source_capability": "CAP-125",
            "source_contract_class": "EXPLICIT",
            "source_cluster": "C07",
            "work_type": "ENGINE",
            "owner": "ActionSensor/Directionality",
            "response_occurrence_is_semantic_valence": False,
            "response_occurrence_is_same_code_reciprocity":
                False,
            "receive_or_non_reject_is_same_code_reciprocity":
                False,
            "direct_reply_is_same_code_reciprocity": False,
            "comfortable_same_domain_response_is_same_code":
                False,
            "same_code_reciprocity_requires_explicit_support":
                True,
            "level5_requires_explicit_directionality_support":
                True,
            "level5_writes_initiator_state": False,
            "level5_writes_reinitiation_state": False,
            "level5_writes_escalation_state": False,
            "reciprocity_implies_sustain": False,
            "reciprocity_implies_initiation": False,
            "reciprocity_implies_reinitiation": False,
            "reciprocity_implies_escalation": False,
            "reciprocity_implies_consent": False,
            "reciprocity_implies_formal_selection": False,
            "source_evidence_mutated": False,
            "wall_state_mutated": False,
            "relationship_state_mutated": False,
            "live_lane_mutated": False,
            "historical_lane_mutated": False,
        }
        return (
            matched_levels,
            reciprocity_level,
            semantic_class,
            status,
            metadata,
        )

    @staticmethod
    def _reciprocity_source_manifest_sha256(
        *,
        relation_id: str,
        probe_event_id: str,
        response_event_id: str | None,
        feature_manifest: dict[str, Any],
        source_manifest: dict[str, Any],
        reciprocity_level: int | None,
        status: str,
    ) -> str:
        return hashlib.sha256(
            _json(
                {
                    "relation_id": relation_id,
                    "probe_event_id": probe_event_id,
                    "response_event_id": response_event_id,
                    "feature_manifest": feature_manifest,
                    "source_manifest": source_manifest,
                    "reciprocity_level": reciprocity_level,
                    "status": status,
                }
            ).encode("utf-8")
        ).hexdigest()

    @staticmethod
    def _reciprocity_classification_fingerprint(
        *,
        source_manifest_sha256: str,
        matched_levels: list[str],
        semantic_class: str | None,
        metadata: dict[str, Any],
    ) -> str:
        return hashlib.sha256(
            _json(
                {
                    "source_manifest_sha256":
                        source_manifest_sha256,
                    "matched_levels": matched_levels,
                    "semantic_class": semantic_class,
                    "metadata": metadata,
                }
            ).encode("utf-8")
        ).hexdigest()

    def classify_reciprocity(
        self,
        *,
        relation_id: str,
        probe_event_id: str,
        response_event_id: str | None = None,
        response_semantics: dict[str, Any],
        note: str = "",
        actor: str = "system",
    ) -> dict[str, Any]:
        require_no_personal_high_r_reciprocity(provenance=response_semantics)
        relation_id = _clean(relation_id, 300)
        probe_event_id = _clean(probe_event_id, 300)
        response_event_id = (
            _clean(response_event_id, 300) or None
        )
        if not relation_id or not probe_event_id:
            raise ValueError(
                RECIPROCITY_CLASSIFICATION_ERROR
                + ": relation_id and probe_event_id are required"
            )
        if not isinstance(response_semantics, dict):
            raise ValueError(
                RECIPROCITY_CLASSIFICATION_ERROR
                + ": response_semantics must be an object"
            )
        feature_manifest = (
            self._reciprocity_feature_manifest(
                response_semantics
            )
        )
        self.get_relation(relation_id)

        with self.connect() as c:
            probe_row = c.execute(
                """
                SELECT * FROM evidence_events
                WHERE relation_id=? AND event_id=?
                """,
                (relation_id, probe_event_id),
            ).fetchone()
            response_row = (
                c.execute(
                    """
                    SELECT * FROM evidence_events
                    WHERE relation_id=? AND event_id=?
                    """,
                    (relation_id, response_event_id),
                ).fetchone()
                if response_event_id
                else None
            )
        if probe_row is None:
            raise KeyError(probe_event_id)
        if response_event_id and response_row is None:
            raise KeyError(response_event_id)

        probe_event = self._event(probe_row)
        response_event = (
            self._event(response_row)
            if response_row is not None
            else None
        )
        probe_manifest = self._reciprocity_event_manifest(
            probe_event
        )
        response_manifest = (
            self._reciprocity_event_manifest(response_event)
            if response_event is not None
            else None
        )
        source_manifest = {
            "probe": probe_manifest,
            "response": response_manifest,
        }
        events = [probe_event]
        if response_event is not None:
            events.append(response_event)
        source_tier = self._reciprocity_source_tier(
            events
        )
        probe_actor = (
            _clean(
                probe_event.get("actor_person_id"),
                300,
            )
            or None
        )
        response_actor = (
            _clean(
                response_event.get("actor_person_id"),
                300,
            )
            if response_event is not None
            else None
        ) or None
        (
            matched_levels,
            reciprocity_level,
            semantic_class,
            status,
            metadata,
        ) = self._reciprocity_projection(
            feature_manifest=feature_manifest,
            probe_actor_person_id=probe_actor,
            response_actor_person_id=response_actor,
            response_event_present=response_event is not None,
        )
        source_manifest_sha256 = (
            self._reciprocity_source_manifest_sha256(
                relation_id=relation_id,
                probe_event_id=probe_event_id,
                response_event_id=response_event_id,
                feature_manifest=feature_manifest,
                source_manifest=source_manifest,
                reciprocity_level=reciprocity_level,
                status=status,
            )
        )
        fingerprint = (
            self._reciprocity_classification_fingerprint(
                source_manifest_sha256=
                    source_manifest_sha256,
                matched_levels=matched_levels,
                semantic_class=semantic_class,
                metadata=metadata,
            )
        )

        with self.connect() as c:
            rows = c.execute(
                """
                SELECT * FROM action_reciprocity_classifications
                WHERE classification_fingerprint=?
                ORDER BY created_at ASC
                """,
                (fingerprint,),
            ).fetchall()
        for row in rows:
            item = self._reciprocity_classification_item(
                row
            )
            verification = (
                self.verify_reciprocity_classification(
                    item["classification_id"]
                )
            )
            if not verification["ok"]:
                raise RuntimeError(
                    RECIPROCITY_CLASSIFICATION_ERROR
                    + ": existing reciprocity readback verification failed"
                )
            item["verification"] = verification
            item["deduplicated"] = True
            return item

        classification_id = (
            "rel-reciprocity-" + uuid.uuid4().hex
        )
        with self.connect() as c:
            c.execute(
                """
                INSERT INTO action_reciprocity_classifications(
                    classification_id,relation_id,probe_event_id,
                    response_event_id,source_tier,
                    probe_actor_person_id,response_actor_person_id,
                    feature_manifest_json,matched_levels_json,
                    reciprocity_level,semantic_class,status,
                    source_manifest_json,source_manifest_sha256,
                    classification_fingerprint,note,
                    metadata_json,created_at
                ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                """,
                (
                    classification_id,
                    relation_id,
                    probe_event_id,
                    response_event_id,
                    source_tier,
                    probe_actor,
                    response_actor,
                    _json(feature_manifest),
                    _json(matched_levels),
                    reciprocity_level,
                    semantic_class,
                    status,
                    _json(source_manifest),
                    source_manifest_sha256,
                    fingerprint,
                    _clean(note, 8000),
                    _json(metadata),
                    now(),
                ),
            )
            self._audit(
                c,
                relation_id,
                "RECIPROCITY_CLASSIFIED",
                "action_directionality",
                classification_id,
                actor=actor,
                payload={
                    "schema":
                        RECIPROCITY_CLASSIFICATION_SCHEMA,
                    "probe_event_id": probe_event_id,
                    "response_event_id":
                        response_event_id,
                    "reciprocity_level":
                        reciprocity_level,
                    "status": status,
                    "source_tier": source_tier,
                    "receive_promoted_to_same_code":
                        False,
                    "sustain_state_written": False,
                    "reinitiation_state_written": False,
                    "escalation_state_written": False,
                    "consent_inferred": False,
                },
            )
            row = c.execute(
                """
                SELECT * FROM action_reciprocity_classifications
                WHERE classification_id=?
                """,
                (classification_id,),
            ).fetchone()

        item = self._reciprocity_classification_item(
            row
        )
        verification = (
            self.verify_reciprocity_classification(
                classification_id
            )
        )
        if not verification["ok"]:
            raise RuntimeError(
                RECIPROCITY_CLASSIFICATION_ERROR
                + ": reciprocity readback verification failed"
            )
        item["verification"] = verification
        item["deduplicated"] = False
        return item

    def list_reciprocity_classifications(
        self,
        relation_id: str,
        *,
        probe_event_id: str | None = None,
        limit: int = 200,
    ) -> list[dict[str, Any]]:
        relation_id = _clean(relation_id, 300)
        self.get_relation(relation_id)
        where = ["relation_id=?"]
        args: list[Any] = [relation_id]
        if probe_event_id:
            where.append("probe_event_id=?")
            args.append(_clean(probe_event_id, 300))
        args.append(max(1, min(1000, int(limit))))
        with self.connect() as c:
            rows = c.execute(
                f"""
                SELECT * FROM action_reciprocity_classifications
                WHERE {" AND ".join(where)}
                ORDER BY created_at DESC
                LIMIT ?
                """,
                tuple(args),
            ).fetchall()
        return [
            self._reciprocity_classification_item(row)
            for row in rows
        ]

    def verify_reciprocity_classification(
        self,
        classification_id: str,
    ) -> dict[str, Any]:
        classification_id = _clean(
            classification_id,
            300,
        )
        with self.connect() as c:
            row = c.execute(
                """
                SELECT * FROM action_reciprocity_classifications
                WHERE classification_id=?
                """,
                (classification_id,),
            ).fetchone()
        if row is None:
            return {
                "ok": False,
                "schema":
                    RECIPROCITY_CLASSIFICATION_SCHEMA,
                "errors": [
                    "missing_reciprocity_classification"
                ],
            }
        item = self._reciprocity_classification_item(
            row
        )
        errors: list[str] = []

        with self.connect() as c:
            probe_row = c.execute(
                """
                SELECT * FROM evidence_events
                WHERE relation_id=? AND event_id=?
                """,
                (
                    item["relation_id"],
                    item["probe_event_id"],
                ),
            ).fetchone()
            response_row = (
                c.execute(
                    """
                    SELECT * FROM evidence_events
                    WHERE relation_id=? AND event_id=?
                    """,
                    (
                        item["relation_id"],
                        item["response_event_id"],
                    ),
                ).fetchone()
                if item["response_event_id"]
                else None
            )
        if probe_row is None or (
            item["response_event_id"]
            and response_row is None
        ):
            return {
                "ok": False,
                "schema":
                    RECIPROCITY_CLASSIFICATION_SCHEMA,
                "classification_id": classification_id,
                "errors": [
                    "reciprocity_source_event_missing"
                ],
            }

        probe_event = self._event(probe_row)
        response_event = (
            self._event(response_row)
            if response_row is not None
            else None
        )
        expected_source_manifest = {
            "probe":
                self._reciprocity_event_manifest(
                    probe_event
                ),
            "response": (
                self._reciprocity_event_manifest(
                    response_event
                )
                if response_event is not None
                else None
            ),
        }
        events = [probe_event]
        if response_event is not None:
            events.append(response_event)
        expected_source_tier = (
            self._reciprocity_source_tier(events)
        )
        expected_probe_actor = (
            _clean(
                probe_event.get("actor_person_id"),
                300,
            )
            or None
        )
        expected_response_actor = (
            _clean(
                response_event.get("actor_person_id"),
                300,
            )
            if response_event is not None
            else None
        ) or None
        (
            expected_matched_levels,
            expected_level,
            expected_semantic_class,
            expected_status,
            expected_metadata,
        ) = self._reciprocity_projection(
            feature_manifest=item["feature_manifest"],
            probe_actor_person_id=
                expected_probe_actor,
            response_actor_person_id=
                expected_response_actor,
            response_event_present=
                response_event is not None,
        )
        expected_hash = (
            self._reciprocity_source_manifest_sha256(
                relation_id=item["relation_id"],
                probe_event_id=item["probe_event_id"],
                response_event_id=
                    item["response_event_id"],
                feature_manifest=item["feature_manifest"],
                source_manifest=
                    expected_source_manifest,
                reciprocity_level=expected_level,
                status=expected_status,
            )
        )
        checks = (
            (
                item["source_tier"],
                expected_source_tier,
                "reciprocity_source_tier_mismatch",
            ),
            (
                item["probe_actor_person_id"],
                expected_probe_actor,
                "reciprocity_probe_actor_mismatch",
            ),
            (
                item["response_actor_person_id"],
                expected_response_actor,
                "reciprocity_response_actor_mismatch",
            ),
            (
                item["matched_levels"],
                expected_matched_levels,
                "reciprocity_matched_levels_mismatch",
            ),
            (
                item["reciprocity_level"],
                expected_level,
                "reciprocity_level_mismatch",
            ),
            (
                item["semantic_class"],
                expected_semantic_class,
                "reciprocity_semantic_class_mismatch",
            ),
            (
                item["status"],
                expected_status,
                "reciprocity_status_mismatch",
            ),
            (
                item["source_manifest"],
                expected_source_manifest,
                "reciprocity_source_manifest_mismatch",
            ),
            (
                item["metadata"],
                expected_metadata,
                "reciprocity_authority_boundary_mismatch",
            ),
            (
                item["source_manifest_sha256"],
                expected_hash,
                "reciprocity_source_manifest_hash_mismatch",
            ),
        )
        for actual, expected, error in checks:
            if actual != expected:
                errors.append(error)

        expected_fingerprint = (
            self._reciprocity_classification_fingerprint(
                source_manifest_sha256=expected_hash,
                matched_levels=
                    expected_matched_levels,
                semantic_class=
                    expected_semantic_class,
                metadata=expected_metadata,
            )
        )
        if (
            item["classification_fingerprint"]
            != expected_fingerprint
        ):
            errors.append(
                "reciprocity_classification_fingerprint_mismatch"
            )

        return {
            "ok": not errors,
            "schema":
                RECIPROCITY_CLASSIFICATION_SCHEMA,
            "owner": "ActionSensor/Directionality",
            "classification_id": classification_id,
            "relation_id": item["relation_id"],
            "reciprocity_level":
                item["reciprocity_level"],
            "reciprocity_code":
                item["reciprocity_code"],
            "status": item["status"],
            "errors": errors,
            "authority": {
                "receive_non_reject_is_same_code_reciprocity":
                    False,
                "reciprocity_implies_sustain": False,
                "reciprocity_implies_reinitiation": False,
                "reciprocity_implies_escalation": False,
                "reciprocity_implies_consent": False,
                "source_evidence_mutated": False,
            },
        }

    @staticmethod
    def _sustain_classification_item(
        row: sqlite3.Row,
    ) -> dict[str, Any]:
        item = dict(row)
        item["episode_event_ids"] = _decode(
            item.pop("episode_event_ids_json"),
            [],
        )
        item["episode_manifest"] = _decode(
            item.pop("episode_manifest_json"),
            [],
        )
        item["continuity_semantics"] = _decode(
            item.pop("continuity_semantics_json"),
            {},
        )
        item["metadata"] = _decode(
            item.pop("metadata_json"),
            {},
        )
        item["schema"] = SUSTAIN_CLASSIFICATION_SCHEMA
        item["owner"] = "ActionSensor/Continuity"
        return item

    @staticmethod
    def _sustain_event_manifest(
        event: dict[str, Any],
        *,
        ordinal: int,
    ) -> dict[str, Any]:
        return {
            "ordinal": int(ordinal),
            "event_id": event["event_id"],
            "actor_person_id":
                event.get("actor_person_id"),
            "target_person_id":
                event.get("target_person_id"),
            "event_time": event["event_time"],
            "available_to_engine_at":
                event["available_to_engine_at"],
            "ingested_at": event["ingested_at"],
            "source_kind": event["source_kind"],
            "source_ref": event["source_ref"],
            "source_revision_id":
                event["source_revision_id"],
            "evidence_unit_id":
                event["evidence_unit_id"],
            "event_origin": event["event_origin"],
            "source_tier": event["source_tier"],
            "runtime_eligible":
                bool(event["runtime_eligible"]),
        }

    @staticmethod
    def _sustain_source_tier(
        episode_manifest: list[dict[str, Any]],
    ) -> str:
        rank = {"tier1": 1, "tier2": 2, "tier3": 3}
        tiers = [
            str(item.get("source_tier") or "").lower()
            for item in episode_manifest
        ]
        if not tiers or any(tier not in rank for tier in tiers):
            return "unknown"
        return max(tiers, key=lambda tier: rank[tier])

    @staticmethod
    def _sustain_semantics_manifest(
        semantics: dict[str, Any],
    ) -> dict[str, Any]:
        if not isinstance(semantics, dict):
            raise ValueError(
                SUSTAIN_CLASSIFICATION_ERROR
                + ": continuity_semantics must be an object"
            )
        allowed = {
            "voluntary_continuation_across_fresh_turns",
            "explicit_branch_end_without_voluntary_continuation",
            "unread_or_unseen",
            "insufficient_resolution_window",
            "fresh_turn_count",
        }
        unknown = sorted(set(semantics) - allowed)
        if unknown:
            raise ValueError(
                SUSTAIN_CLASSIFICATION_ERROR
                + ": unsupported continuity semantic(s): "
                + ",".join(unknown)
            )
        normalized: dict[str, Any] = {
            "voluntary_continuation_across_fresh_turns": None,
            "explicit_branch_end_without_voluntary_continuation": None,
            "unread_or_unseen": False,
            "insufficient_resolution_window": False,
            "fresh_turn_count": 0,
        }
        for key in (
            "voluntary_continuation_across_fresh_turns",
            "explicit_branch_end_without_voluntary_continuation",
            "unread_or_unseen",
            "insufficient_resolution_window",
        ):
            if key not in semantics:
                continue
            value = semantics[key]
            if value is None:
                continue
            if not isinstance(value, bool):
                raise ValueError(
                    SUSTAIN_CLASSIFICATION_ERROR
                    + f": {key} must be boolean"
                )
            normalized[key] = value
        if "fresh_turn_count" in semantics:
            try:
                count = int(semantics["fresh_turn_count"])
            except (TypeError, ValueError) as exc:
                raise ValueError(
                    SUSTAIN_CLASSIFICATION_ERROR
                    + ": fresh_turn_count must be an integer"
                ) from exc
            if count < 0:
                raise ValueError(
                    SUSTAIN_CLASSIFICATION_ERROR
                    + ": fresh_turn_count must be non-negative"
                )
            normalized["fresh_turn_count"] = count
        return normalized

    @staticmethod
    def _sustain_projection(
        *,
        continuity_semantics: dict[str, Any],
        episode_event_count: int,
    ) -> tuple[
        str,
        str,
        int,
        dict[str, Any],
    ]:
        voluntary = continuity_semantics.get(
            "voluntary_continuation_across_fresh_turns"
        )
        ended = continuity_semantics.get(
            "explicit_branch_end_without_voluntary_continuation"
        )
        unread = bool(
            continuity_semantics.get("unread_or_unseen")
        )
        unresolved_window = bool(
            continuity_semantics.get(
                "insufficient_resolution_window"
            )
        )
        fresh_turn_count = int(
            continuity_semantics.get("fresh_turn_count") or 0
        )

        if voluntary is True and ended is True:
            sustain_state = "UNKNOWN"
            status = "UNKNOWN_CONFLICT"
        elif unread or unresolved_window:
            sustain_state = "UNKNOWN"
            status = "UNKNOWN_UNRESOLVED"
        elif voluntary is True:
            if fresh_turn_count < 2 or episode_event_count < 2:
                raise ValueError(
                    SUSTAIN_CLASSIFICATION_ERROR
                    + ": sustained continuation requires at least two fresh turns/events"
                )
            sustain_state = "SUSTAINED"
            status = "CLASSIFIED"
        elif ended is True:
            sustain_state = "NOT_SUSTAINED"
            status = "CLASSIFIED"
        else:
            sustain_state = "UNKNOWN"
            status = "UNKNOWN_NO_DATA"

        metadata = {
            "source_capability": "CAP-126",
            "source_contract_class": "EXPLICIT",
            "source_cluster": "C07",
            "work_type": "ENGINE",
            "owner": "ActionSensor/Continuity",
            "sustain_means_voluntary_continuation_across_fresh_turns":
                True,
            "single_response_is_sustain": False,
            "receipt_is_sustain": False,
            "same_domain_response_is_sustain": False,
            "reciprocity_automatically_installs_sustain": False,
            "unread_time_is_negative_sustain": False,
            "unseen_time_is_negative_sustain": False,
            "insufficient_resolution_window_is_failure": False,
            "branch_end_without_observation_is_failure": False,
            "sustain_implies_initiation": False,
            "sustain_implies_reinitiation": False,
            "sustain_implies_escalation": False,
            "sustain_implies_consent": False,
            "sustain_implies_formal_selection": False,
            "source_evidence_mutated": False,
            "wall_state_mutated": False,
            "relationship_state_mutated": False,
            "live_lane_mutated": False,
            "historical_lane_mutated": False,
        }
        return (
            sustain_state,
            status,
            fresh_turn_count,
            metadata,
        )

    @staticmethod
    def _sustain_source_manifest_sha256(
        *,
        relation_id: str,
        episode_event_ids: list[str],
        episode_manifest: list[dict[str, Any]],
        continuity_semantics: dict[str, Any],
        sustain_state: str,
        status: str,
    ) -> str:
        return hashlib.sha256(
            _json(
                {
                    "relation_id": relation_id,
                    "episode_event_ids": episode_event_ids,
                    "episode_manifest": episode_manifest,
                    "continuity_semantics":
                        continuity_semantics,
                    "sustain_state": sustain_state,
                    "status": status,
                }
            ).encode("utf-8")
        ).hexdigest()

    @staticmethod
    def _sustain_classification_fingerprint(
        *,
        source_manifest_sha256: str,
        source_tier: str,
        fresh_turn_count: int,
        metadata: dict[str, Any],
    ) -> str:
        return hashlib.sha256(
            _json(
                {
                    "source_manifest_sha256":
                        source_manifest_sha256,
                    "source_tier": source_tier,
                    "fresh_turn_count":
                        int(fresh_turn_count),
                    "metadata": metadata,
                }
            ).encode("utf-8")
        ).hexdigest()

    def classify_sustain(
        self,
        *,
        relation_id: str,
        episode_event_ids: list[str],
        continuity_semantics: dict[str, Any],
        note: str = "",
        actor: str = "system",
    ) -> dict[str, Any]:
        relation_id = _clean(relation_id, 300)
        if not relation_id:
            raise ValueError(
                SUSTAIN_CLASSIFICATION_ERROR
                + ": relation_id is required"
            )
        if not isinstance(episode_event_ids, list):
            raise ValueError(
                SUSTAIN_CLASSIFICATION_ERROR
                + ": episode_event_ids must be a list"
            )
        cleaned_ids = [
            _clean(value, 300)
            for value in episode_event_ids
        ]
        if not cleaned_ids or any(not value for value in cleaned_ids):
            raise ValueError(
                SUSTAIN_CLASSIFICATION_ERROR
                + ": episode_event_ids must contain governed event ids"
            )
        if len(set(cleaned_ids)) != len(cleaned_ids):
            raise ValueError(
                SUSTAIN_CLASSIFICATION_ERROR
                + ": episode_event_ids cannot repeat an event"
            )
        normalized_semantics = (
            self._sustain_semantics_manifest(
                continuity_semantics
            )
        )
        self.get_relation(relation_id)

        episode_manifest: list[dict[str, Any]] = []
        with self.connect() as c:
            for ordinal, event_id in enumerate(cleaned_ids):
                row = c.execute(
                    """
                    SELECT * FROM evidence_events
                    WHERE relation_id=? AND event_id=?
                    """,
                    (relation_id, event_id),
                ).fetchone()
                if row is None:
                    raise KeyError(event_id)
                episode_manifest.append(
                    self._sustain_event_manifest(
                        self._event(row),
                        ordinal=ordinal,
                    )
                )

        (
            sustain_state,
            status,
            fresh_turn_count,
            metadata,
        ) = self._sustain_projection(
            continuity_semantics=normalized_semantics,
            episode_event_count=len(episode_manifest),
        )
        source_tier = self._sustain_source_tier(
            episode_manifest
        )
        source_manifest_sha256 = (
            self._sustain_source_manifest_sha256(
                relation_id=relation_id,
                episode_event_ids=cleaned_ids,
                episode_manifest=episode_manifest,
                continuity_semantics=
                    normalized_semantics,
                sustain_state=sustain_state,
                status=status,
            )
        )
        fingerprint = (
            self._sustain_classification_fingerprint(
                source_manifest_sha256=
                    source_manifest_sha256,
                source_tier=source_tier,
                fresh_turn_count=fresh_turn_count,
                metadata=metadata,
            )
        )

        with self.connect() as c:
            rows = c.execute(
                """
                SELECT * FROM action_sustain_classifications
                WHERE classification_fingerprint=?
                ORDER BY created_at ASC
                """,
                (fingerprint,),
            ).fetchall()
        for row in rows:
            item = self._sustain_classification_item(row)
            verification = (
                self.verify_sustain_classification(
                    item["classification_id"]
                )
            )
            if not verification["ok"]:
                raise RuntimeError(
                    SUSTAIN_CLASSIFICATION_ERROR
                    + ": existing sustain readback verification failed"
                )
            item["verification"] = verification
            item["deduplicated"] = True
            return item

        classification_id = (
            "rel-sustain-" + uuid.uuid4().hex
        )
        with self.connect() as c:
            c.execute(
                """
                INSERT INTO action_sustain_classifications(
                    classification_id,relation_id,
                    episode_event_ids_json,episode_manifest_json,
                    source_tier,fresh_turn_count,
                    sustain_state,status,
                    continuity_semantics_json,
                    source_manifest_sha256,
                    classification_fingerprint,note,
                    metadata_json,created_at
                ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                """,
                (
                    classification_id,
                    relation_id,
                    _json(cleaned_ids),
                    _json(episode_manifest),
                    source_tier,
                    fresh_turn_count,
                    sustain_state,
                    status,
                    _json(normalized_semantics),
                    source_manifest_sha256,
                    fingerprint,
                    _clean(note, 8000),
                    _json(metadata),
                    now(),
                ),
            )
            self._audit(
                c,
                relation_id,
                "SUSTAIN_CLASSIFIED",
                "action_continuity",
                classification_id,
                actor=actor,
                payload={
                    "schema":
                        SUSTAIN_CLASSIFICATION_SCHEMA,
                    "episode_event_ids": cleaned_ids,
                    "fresh_turn_count":
                        fresh_turn_count,
                    "sustain_state": sustain_state,
                    "status": status,
                    "source_tier": source_tier,
                    "unread_as_failure": False,
                    "reciprocity_state_written": False,
                    "reinitiation_state_written": False,
                    "escalation_state_written": False,
                    "consent_inferred": False,
                },
            )
            row = c.execute(
                """
                SELECT * FROM action_sustain_classifications
                WHERE classification_id=?
                """,
                (classification_id,),
            ).fetchone()

        item = self._sustain_classification_item(row)
        verification = (
            self.verify_sustain_classification(
                classification_id
            )
        )
        if not verification["ok"]:
            raise RuntimeError(
                SUSTAIN_CLASSIFICATION_ERROR
                + ": sustain readback verification failed"
            )
        item["verification"] = verification
        item["deduplicated"] = False
        return item

    def list_sustain_classifications(
        self,
        relation_id: str,
        *,
        limit: int = 200,
    ) -> list[dict[str, Any]]:
        relation_id = _clean(relation_id, 300)
        self.get_relation(relation_id)
        with self.connect() as c:
            rows = c.execute(
                """
                SELECT * FROM action_sustain_classifications
                WHERE relation_id=?
                ORDER BY created_at DESC
                LIMIT ?
                """,
                (
                    relation_id,
                    max(1, min(1000, int(limit))),
                ),
            ).fetchall()
        return [
            self._sustain_classification_item(row)
            for row in rows
        ]

    def verify_sustain_classification(
        self,
        classification_id: str,
    ) -> dict[str, Any]:
        classification_id = _clean(
            classification_id,
            300,
        )
        with self.connect() as c:
            row = c.execute(
                """
                SELECT * FROM action_sustain_classifications
                WHERE classification_id=?
                """,
                (classification_id,),
            ).fetchone()
        if row is None:
            return {
                "ok": False,
                "schema": SUSTAIN_CLASSIFICATION_SCHEMA,
                "errors": ["missing_sustain_classification"],
            }
        item = self._sustain_classification_item(row)
        errors: list[str] = []

        expected_manifest: list[dict[str, Any]] = []
        with self.connect() as c:
            for ordinal, event_id in enumerate(
                item["episode_event_ids"]
            ):
                row = c.execute(
                    """
                    SELECT * FROM evidence_events
                    WHERE relation_id=? AND event_id=?
                    """,
                    (item["relation_id"], event_id),
                ).fetchone()
                if row is None:
                    return {
                        "ok": False,
                        "schema":
                            SUSTAIN_CLASSIFICATION_SCHEMA,
                        "classification_id":
                            classification_id,
                        "errors": [
                            "sustain_source_event_missing"
                        ],
                    }
                expected_manifest.append(
                    self._sustain_event_manifest(
                        self._event(row),
                        ordinal=ordinal,
                    )
                )

        expected_tier = self._sustain_source_tier(
            expected_manifest
        )
        (
            expected_state,
            expected_status,
            expected_fresh_turn_count,
            expected_metadata,
        ) = self._sustain_projection(
            continuity_semantics=
                item["continuity_semantics"],
            episode_event_count=len(expected_manifest),
        )
        expected_hash = (
            self._sustain_source_manifest_sha256(
                relation_id=item["relation_id"],
                episode_event_ids=
                    item["episode_event_ids"],
                episode_manifest=expected_manifest,
                continuity_semantics=
                    item["continuity_semantics"],
                sustain_state=expected_state,
                status=expected_status,
            )
        )
        checks = (
            (
                item["episode_manifest"],
                expected_manifest,
                "sustain_episode_manifest_mismatch",
            ),
            (
                item["source_tier"],
                expected_tier,
                "sustain_source_tier_mismatch",
            ),
            (
                int(item["fresh_turn_count"]),
                expected_fresh_turn_count,
                "sustain_fresh_turn_count_mismatch",
            ),
            (
                item["sustain_state"],
                expected_state,
                "sustain_state_mismatch",
            ),
            (
                item["status"],
                expected_status,
                "sustain_status_mismatch",
            ),
            (
                item["metadata"],
                expected_metadata,
                "sustain_authority_boundary_mismatch",
            ),
            (
                item["source_manifest_sha256"],
                expected_hash,
                "sustain_source_manifest_hash_mismatch",
            ),
        )
        for actual, expected, error in checks:
            if actual != expected:
                errors.append(error)

        expected_fingerprint = (
            self._sustain_classification_fingerprint(
                source_manifest_sha256=expected_hash,
                source_tier=expected_tier,
                fresh_turn_count=
                    expected_fresh_turn_count,
                metadata=expected_metadata,
            )
        )
        if (
            item["classification_fingerprint"]
            != expected_fingerprint
        ):
            errors.append(
                "sustain_classification_fingerprint_mismatch"
            )

        return {
            "ok": not errors,
            "schema": SUSTAIN_CLASSIFICATION_SCHEMA,
            "owner": "ActionSensor/Continuity",
            "classification_id": classification_id,
            "relation_id": item["relation_id"],
            "sustain_state": item["sustain_state"],
            "status": item["status"],
            "fresh_turn_count":
                item["fresh_turn_count"],
            "errors": errors,
            "authority": {
                "single_response_is_sustain": False,
                "reciprocity_automatically_installs_sustain":
                    False,
                "unread_time_is_negative_sustain": False,
                "insufficient_resolution_window_is_failure":
                    False,
                "sustain_implies_reinitiation": False,
                "sustain_implies_escalation": False,
                "sustain_implies_consent": False,
                "source_evidence_mutated": False,
            },
        }

    @staticmethod
    def _reinitiation_classification_item(
        row: sqlite3.Row,
    ) -> dict[str, Any]:
        item = dict(row)
        item["prior_episode_event_ids"] = _decode(
            item.pop("prior_episode_event_ids_json"),
            [],
        )
        item["return_episode_event_ids"] = _decode(
            item.pop("return_episode_event_ids_json"),
            [],
        )
        item["prior_episode_manifest"] = _decode(
            item.pop("prior_episode_manifest_json"),
            [],
        )
        item["return_episode_manifest"] = _decode(
            item.pop("return_episode_manifest_json"),
            [],
        )
        item["separation_semantics"] = _decode(
            item.pop("separation_semantics_json"),
            {},
        )
        item["metadata"] = _decode(
            item.pop("metadata_json"),
            {},
        )
        item["schema"] = REINITIATION_CLASSIFICATION_SCHEMA
        item["owner"] = "ActionSensor/Directionality"
        return item

    @staticmethod
    def _reinitiation_event_manifest(
        event: dict[str, Any],
        *,
        ordinal: int,
    ) -> dict[str, Any]:
        return {
            "ordinal": int(ordinal),
            "event_id": event["event_id"],
            "actor_person_id":
                event.get("actor_person_id"),
            "target_person_id":
                event.get("target_person_id"),
            "event_time": event["event_time"],
            "available_to_engine_at":
                event["available_to_engine_at"],
            "ingested_at": event["ingested_at"],
            "source_kind": event["source_kind"],
            "source_ref": event["source_ref"],
            "source_revision_id":
                event["source_revision_id"],
            "evidence_unit_id":
                event["evidence_unit_id"],
            "event_origin": event["event_origin"],
            "source_tier": event["source_tier"],
            "runtime_eligible":
                bool(event["runtime_eligible"]),
        }

    @staticmethod
    def _reinitiation_source_tier(
        manifests: list[dict[str, Any]],
    ) -> str:
        rank = {"tier1": 1, "tier2": 2, "tier3": 3}
        tiers = [
            str(item.get("source_tier") or "").lower()
            for item in manifests
        ]
        if not tiers or any(tier not in rank for tier in tiers):
            return "unknown"
        return max(tiers, key=lambda tier: rank[tier])

    @staticmethod
    def _reinitiation_semantics_manifest(
        semantics: dict[str, Any],
    ) -> dict[str, Any]:
        if not isinstance(semantics, dict):
            raise ValueError(
                REINITIATION_CLASSIFICATION_ERROR
                + ": separation_semantics must be an object"
            )
        allowed = {
            "separate_later_episode",
            "independent_return",
            "same_burst_continuation",
            "insufficient_episode_boundary_evidence",
            "source_basis",
        }
        unknown = sorted(set(semantics) - allowed)
        if unknown:
            raise ValueError(
                REINITIATION_CLASSIFICATION_ERROR
                + ": unsupported separation semantic(s): "
                + ",".join(unknown)
            )
        normalized: dict[str, Any] = {
            "separate_later_episode": None,
            "independent_return": None,
            "same_burst_continuation": None,
            "insufficient_episode_boundary_evidence": False,
            "source_basis": None,
        }
        for key in (
            "separate_later_episode",
            "independent_return",
            "same_burst_continuation",
            "insufficient_episode_boundary_evidence",
        ):
            if key not in semantics:
                continue
            value = semantics[key]
            if value is None:
                continue
            if not isinstance(value, bool):
                raise ValueError(
                    REINITIATION_CLASSIFICATION_ERROR
                    + f": {key} must be boolean"
                )
            normalized[key] = value
        if "source_basis" in semantics:
            basis = _clean(semantics.get("source_basis"), 2000)
            normalized["source_basis"] = basis or None
        return normalized

    def _reinitiation_projection(
        self,
        *,
        relation_id: str,
        prior_episode_event_ids: list[str],
        return_episode_event_ids: list[str],
        separation_semantics: dict[str, Any],
    ) -> tuple[
        list[dict[str, Any]],
        list[dict[str, Any]],
        str,
        str | None,
        str,
        str,
        dict[str, Any],
        dict[str, Any],
    ]:
        relation = self.get_relation(relation_id)
        participants = {
            str(relation["person_a_id"]),
            str(relation["person_b_id"]),
        }

        def _clean_episode(
            values: list[str],
            *,
            label: str,
        ) -> list[str]:
            if not isinstance(values, list):
                raise ValueError(
                    REINITIATION_CLASSIFICATION_ERROR
                    + f": {label} must be a list"
                )
            cleaned = [_clean(value, 300) for value in values]
            if not cleaned or any(not value for value in cleaned):
                raise ValueError(
                    REINITIATION_CLASSIFICATION_ERROR
                    + f": {label} must contain governed event ids"
                )
            if len(set(cleaned)) != len(cleaned):
                raise ValueError(
                    REINITIATION_CLASSIFICATION_ERROR
                    + f": {label} cannot repeat an event"
                )
            return cleaned

        prior_ids = _clean_episode(
            prior_episode_event_ids,
            label="prior_episode_event_ids",
        )
        return_ids = _clean_episode(
            return_episode_event_ids,
            label="return_episode_event_ids",
        )
        overlap = sorted(set(prior_ids) & set(return_ids))
        if overlap:
            raise ValueError(
                REINITIATION_CLASSIFICATION_ERROR
                + ": prior and return episodes cannot share events"
            )
        normalized_semantics = (
            self._reinitiation_semantics_manifest(
                separation_semantics
            )
        )

        def _manifest(
            event_ids: list[str],
        ) -> list[dict[str, Any]]:
            manifest: list[dict[str, Any]] = []
            with self.connect() as c:
                for ordinal, event_id in enumerate(event_ids):
                    row = c.execute(
                        """
                        SELECT * FROM evidence_events
                        WHERE relation_id=? AND event_id=?
                        """,
                        (relation_id, event_id),
                    ).fetchone()
                    if row is None:
                        raise KeyError(event_id)
                    manifest.append(
                        self._reinitiation_event_manifest(
                            self._event(row),
                            ordinal=ordinal,
                        )
                    )
            return manifest

        prior_manifest = _manifest(prior_ids)
        return_manifest = _manifest(return_ids)
        all_manifest = prior_manifest + return_manifest
        source_tier = self._reinitiation_source_tier(
            all_manifest
        )
        first_return_actor = (
            _clean(
                return_manifest[0].get("actor_person_id"),
                300,
            )
            or None
        )

        separate = normalized_semantics[
            "separate_later_episode"
        ]
        independent = normalized_semantics[
            "independent_return"
        ]
        same_burst = normalized_semantics[
            "same_burst_continuation"
        ]
        unresolved = bool(
            normalized_semantics[
                "insufficient_episode_boundary_evidence"
            ]
        )

        conflict = bool(
            (same_burst is True and (
                separate is True or independent is True
            ))
            or (
                separate is False
                and independent is True
            )
        )
        if conflict:
            reinitiation_state = "UNKNOWN"
            status = "UNKNOWN_CONFLICT"
            reinitiator_person_id = None
        elif unresolved:
            reinitiation_state = "UNKNOWN"
            status = "UNKNOWN_UNRESOLVED"
            reinitiator_person_id = None
        elif (
            separate is True
            and independent is True
            and same_burst is not True
        ):
            if first_return_actor in participants:
                reinitiation_state = "REINITIATED"
                status = "CLASSIFIED"
                reinitiator_person_id = first_return_actor
            else:
                reinitiation_state = "UNKNOWN"
                status = "UNKNOWN_NO_DATA"
                reinitiator_person_id = None
        elif (
            same_burst is True
            or separate is False
            or independent is False
        ):
            reinitiation_state = "NOT_REINITIATED"
            status = "CLASSIFIED"
            reinitiator_person_id = None
        else:
            reinitiation_state = "UNKNOWN"
            status = "UNKNOWN_NO_DATA"
            reinitiator_person_id = None

        metadata = {
            "source_capability": "CAP-127",
            "source_contract_class": "EXPLICIT",
            "source_cluster": "C07",
            "work_type": "ENGINE",
            "owner": "ActionSensor/Directionality",
            "reinitiation_requires_separate_later_episode":
                True,
            "reinitiation_requires_independent_return":
                True,
            "same_burst_continuation_is_reinitiation":
                False,
            "time_gap_alone_is_reinitiation": False,
            "return_episode_order_preserved": True,
            "prior_episode_order_preserved": True,
            "classifier_reorders_episode_history": False,
            "reciprocity_implies_reinitiation": False,
            "sustain_implies_reinitiation": False,
            "rung_height_implies_reinitiation": False,
            "initiator_state_rewritten": False,
            "escalation_state_written": False,
            "formal_selection_inferred": False,
            "consent_inferred": False,
            "source_evidence_mutated": False,
            "wall_state_mutated": False,
            "relationship_state_mutated": False,
            "live_lane_mutated": False,
            "historical_lane_mutated": False,
        }
        return (
            prior_manifest,
            return_manifest,
            source_tier,
            reinitiator_person_id,
            reinitiation_state,
            status,
            normalized_semantics,
            metadata,
        )

    @staticmethod
    def _reinitiation_source_manifest_sha256(
        *,
        relation_id: str,
        prior_episode_event_ids: list[str],
        return_episode_event_ids: list[str],
        prior_episode_manifest: list[dict[str, Any]],
        return_episode_manifest: list[dict[str, Any]],
        separation_semantics: dict[str, Any],
        reinitiation_state: str,
        status: str,
    ) -> str:
        return hashlib.sha256(
            _json(
                {
                    "relation_id": relation_id,
                    "prior_episode_event_ids":
                        prior_episode_event_ids,
                    "return_episode_event_ids":
                        return_episode_event_ids,
                    "prior_episode_manifest":
                        prior_episode_manifest,
                    "return_episode_manifest":
                        return_episode_manifest,
                    "separation_semantics":
                        separation_semantics,
                    "reinitiation_state":
                        reinitiation_state,
                    "status": status,
                }
            ).encode("utf-8")
        ).hexdigest()

    @staticmethod
    def _reinitiation_classification_fingerprint(
        *,
        source_manifest_sha256: str,
        source_tier: str,
        reinitiator_person_id: str | None,
        metadata: dict[str, Any],
    ) -> str:
        return hashlib.sha256(
            _json(
                {
                    "source_manifest_sha256":
                        source_manifest_sha256,
                    "source_tier": source_tier,
                    "reinitiator_person_id":
                        reinitiator_person_id,
                    "metadata": metadata,
                }
            ).encode("utf-8")
        ).hexdigest()

    def classify_reinitiation(
        self,
        *,
        relation_id: str,
        prior_episode_event_ids: list[str],
        return_episode_event_ids: list[str],
        separation_semantics: dict[str, Any],
        note: str = "",
        actor: str = "system",
    ) -> dict[str, Any]:
        require_no_personal_expressive_high_r_initiation(provenance=separation_semantics)
        require_no_personal_rc_initiation(provenance=separation_semantics)
        relation_id = _clean(relation_id, 300)
        if not relation_id:
            raise ValueError(
                REINITIATION_CLASSIFICATION_ERROR
                + ": relation_id is required"
            )
        if not isinstance(separation_semantics, dict):
            raise ValueError(
                REINITIATION_CLASSIFICATION_ERROR
                + ": separation_semantics must be an object"
            )
        (
            prior_manifest,
            return_manifest,
            source_tier,
            reinitiator_person_id,
            reinitiation_state,
            status,
            normalized_semantics,
            metadata,
        ) = self._reinitiation_projection(
            relation_id=relation_id,
            prior_episode_event_ids=
                prior_episode_event_ids,
            return_episode_event_ids=
                return_episode_event_ids,
            separation_semantics=
                separation_semantics,
        )
        prior_ids = [
            str(item["event_id"])
            for item in prior_manifest
        ]
        return_ids = [
            str(item["event_id"])
            for item in return_manifest
        ]
        source_manifest_sha256 = (
            self._reinitiation_source_manifest_sha256(
                relation_id=relation_id,
                prior_episode_event_ids=prior_ids,
                return_episode_event_ids=return_ids,
                prior_episode_manifest=prior_manifest,
                return_episode_manifest=return_manifest,
                separation_semantics=
                    normalized_semantics,
                reinitiation_state=
                    reinitiation_state,
                status=status,
            )
        )
        fingerprint = (
            self._reinitiation_classification_fingerprint(
                source_manifest_sha256=
                    source_manifest_sha256,
                source_tier=source_tier,
                reinitiator_person_id=
                    reinitiator_person_id,
                metadata=metadata,
            )
        )

        with self.connect() as c:
            rows = c.execute(
                """
                SELECT *
                FROM action_reinitiation_classifications
                WHERE classification_fingerprint=?
                ORDER BY created_at ASC
                """,
                (fingerprint,),
            ).fetchall()
        for row in rows:
            item = self._reinitiation_classification_item(
                row
            )
            verification = (
                self.verify_reinitiation_classification(
                    item["classification_id"]
                )
            )
            if not verification["ok"]:
                raise RuntimeError(
                    REINITIATION_CLASSIFICATION_ERROR
                    + ": existing re-initiation readback verification failed"
                )
            item["verification"] = verification
            item["deduplicated"] = True
            return item

        classification_id = (
            "rel-reinit-" + uuid.uuid4().hex
        )
        with self.connect() as c:
            c.execute(
                """
                INSERT INTO action_reinitiation_classifications(
                    classification_id,relation_id,
                    prior_episode_event_ids_json,
                    return_episode_event_ids_json,
                    prior_episode_manifest_json,
                    return_episode_manifest_json,
                    source_tier,reinitiator_person_id,
                    reinitiation_state,status,
                    separation_semantics_json,
                    source_manifest_sha256,
                    classification_fingerprint,
                    note,metadata_json,created_at
                ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                """,
                (
                    classification_id,
                    relation_id,
                    _json(prior_ids),
                    _json(return_ids),
                    _json(prior_manifest),
                    _json(return_manifest),
                    source_tier,
                    reinitiator_person_id,
                    reinitiation_state,
                    status,
                    _json(normalized_semantics),
                    source_manifest_sha256,
                    fingerprint,
                    _clean(note, 8000),
                    _json(metadata),
                    now(),
                ),
            )
            self._audit(
                c,
                relation_id,
                "REINITIATION_CLASSIFIED",
                "action_directionality",
                classification_id,
                actor=actor,
                payload={
                    "schema":
                        REINITIATION_CLASSIFICATION_SCHEMA,
                    "prior_episode_event_ids":
                        prior_ids,
                    "return_episode_event_ids":
                        return_ids,
                    "reinitiator_person_id":
                        reinitiator_person_id,
                    "reinitiation_state":
                        reinitiation_state,
                    "status": status,
                    "source_tier": source_tier,
                    "same_burst_promoted": False,
                    "reciprocity_state_used": False,
                    "sustain_state_used": False,
                    "escalation_state_written": False,
                    "consent_inferred": False,
                },
            )
            row = c.execute(
                """
                SELECT *
                FROM action_reinitiation_classifications
                WHERE classification_id=?
                """,
                (classification_id,),
            ).fetchone()

        item = self._reinitiation_classification_item(row)
        verification = (
            self.verify_reinitiation_classification(
                classification_id
            )
        )
        if not verification["ok"]:
            raise RuntimeError(
                REINITIATION_CLASSIFICATION_ERROR
                + ": re-initiation readback verification failed"
            )
        item["verification"] = verification
        item["deduplicated"] = False
        return item

    def list_reinitiation_classifications(
        self,
        relation_id: str,
        *,
        limit: int = 200,
    ) -> list[dict[str, Any]]:
        relation_id = _clean(relation_id, 300)
        self.get_relation(relation_id)
        with self.connect() as c:
            rows = c.execute(
                """
                SELECT *
                FROM action_reinitiation_classifications
                WHERE relation_id=?
                ORDER BY created_at DESC
                LIMIT ?
                """,
                (
                    relation_id,
                    max(1, min(1000, int(limit))),
                ),
            ).fetchall()
        return [
            self._reinitiation_classification_item(row)
            for row in rows
        ]

    def verify_reinitiation_classification(
        self,
        classification_id: str,
    ) -> dict[str, Any]:
        classification_id = _clean(
            classification_id,
            300,
        )
        with self.connect() as c:
            row = c.execute(
                """
                SELECT *
                FROM action_reinitiation_classifications
                WHERE classification_id=?
                """,
                (classification_id,),
            ).fetchone()
        if row is None:
            return {
                "ok": False,
                "schema":
                    REINITIATION_CLASSIFICATION_SCHEMA,
                "errors": [
                    "missing_reinitiation_classification"
                ],
            }

        item = self._reinitiation_classification_item(
            row
        )
        errors: list[str] = []
        try:
            (
                expected_prior_manifest,
                expected_return_manifest,
                expected_source_tier,
                expected_reinitiator_person_id,
                expected_state,
                expected_status,
                expected_semantics,
                expected_metadata,
            ) = self._reinitiation_projection(
                relation_id=item["relation_id"],
                prior_episode_event_ids=
                    item["prior_episode_event_ids"],
                return_episode_event_ids=
                    item["return_episode_event_ids"],
                separation_semantics=
                    item["separation_semantics"],
            )
        except KeyError:
            return {
                "ok": False,
                "schema":
                    REINITIATION_CLASSIFICATION_SCHEMA,
                "classification_id":
                    classification_id,
                "errors": [
                    "reinitiation_source_event_missing"
                ],
            }

        expected_hash = (
            self._reinitiation_source_manifest_sha256(
                relation_id=item["relation_id"],
                prior_episode_event_ids=
                    item["prior_episode_event_ids"],
                return_episode_event_ids=
                    item["return_episode_event_ids"],
                prior_episode_manifest=
                    expected_prior_manifest,
                return_episode_manifest=
                    expected_return_manifest,
                separation_semantics=
                    expected_semantics,
                reinitiation_state=expected_state,
                status=expected_status,
            )
        )
        checks = (
            (
                item["prior_episode_manifest"],
                expected_prior_manifest,
                "reinitiation_prior_manifest_mismatch",
            ),
            (
                item["return_episode_manifest"],
                expected_return_manifest,
                "reinitiation_return_manifest_mismatch",
            ),
            (
                item["source_tier"],
                expected_source_tier,
                "reinitiation_source_tier_mismatch",
            ),
            (
                item["reinitiator_person_id"],
                expected_reinitiator_person_id,
                "reinitiation_person_mismatch",
            ),
            (
                item["reinitiation_state"],
                expected_state,
                "reinitiation_state_mismatch",
            ),
            (
                item["status"],
                expected_status,
                "reinitiation_status_mismatch",
            ),
            (
                item["separation_semantics"],
                expected_semantics,
                "reinitiation_semantics_mismatch",
            ),
            (
                item["metadata"],
                expected_metadata,
                "reinitiation_authority_boundary_mismatch",
            ),
            (
                item["source_manifest_sha256"],
                expected_hash,
                "reinitiation_source_manifest_hash_mismatch",
            ),
        )
        for actual, expected, error in checks:
            if actual != expected:
                errors.append(error)

        expected_fingerprint = (
            self._reinitiation_classification_fingerprint(
                source_manifest_sha256=expected_hash,
                source_tier=expected_source_tier,
                reinitiator_person_id=
                    expected_reinitiator_person_id,
                metadata=expected_metadata,
            )
        )
        if (
            item["classification_fingerprint"]
            != expected_fingerprint
        ):
            errors.append(
                "reinitiation_classification_fingerprint_mismatch"
            )

        return {
            "ok": not errors,
            "schema":
                REINITIATION_CLASSIFICATION_SCHEMA,
            "owner": "ActionSensor/Directionality",
            "classification_id": classification_id,
            "relation_id": item["relation_id"],
            "reinitiator_person_id":
                item["reinitiator_person_id"],
            "reinitiation_state":
                item["reinitiation_state"],
            "status": item["status"],
            "errors": errors,
            "authority": {
                "same_burst_continuation_is_reinitiation":
                    False,
                "time_gap_alone_is_reinitiation": False,
                "reciprocity_implies_reinitiation": False,
                "sustain_implies_reinitiation": False,
                "rung_height_implies_reinitiation": False,
                "reinitiation_implies_escalation": False,
                "reinitiation_implies_consent": False,
                "source_evidence_mutated": False,
            },
        }

    @staticmethod
    def _escalation_classification_item(
        row: sqlite3.Row,
    ) -> dict[str, Any]:
        item = dict(row)
        item["directionality_semantics"] = _decode(
            item.pop("directionality_semantics_json"),
            {},
        )
        item["source_manifest"] = _decode(
            item.pop("source_manifest_json"),
            {},
        )
        item["metadata"] = _decode(
            item.pop("metadata_json"),
            {},
        )
        item["prior_rung_code"] = (
            item["domain"] + str(item["prior_rung"])
            if item["prior_rung"] is not None
            and item["domain"] in {"R", "S"}
            else None
        )
        item["current_rung_code"] = (
            item["domain"] + str(item["current_rung"])
            if item["current_rung"] is not None
            and item["domain"] in {"R", "S"}
            else None
        )
        item["schema"] = ESCALATION_CLASSIFICATION_SCHEMA
        item["owner"] = "ActionSensor/Directionality"
        return item

    def _escalation_ladder_assessment(
        self,
        *,
        relation_id: str,
        assessment_id: str,
    ) -> dict[str, Any]:
        assessment_id = _clean(assessment_id, 300)
        if not assessment_id:
            raise ValueError(
                ESCALATION_CLASSIFICATION_ERROR
                + ": ladder assessment id is required"
            )
        if assessment_id.startswith("rel-r-ladder-"):
            table = "r_action_ladder_assessments"
            domain = "R"
            item_loader = self._r_action_ladder_item
            verifier = self.verify_r_action_ladder_assessment
        elif assessment_id.startswith("rel-s-ladder-"):
            table = "s_action_ladder_assessments"
            domain = "S"
            item_loader = self._s_action_ladder_item
            verifier = self.verify_s_action_ladder_assessment
        else:
            raise ValueError(
                ESCALATION_CLASSIFICATION_ERROR
                + ": assessment must be a governed R or S ladder assessment"
            )
        with self.connect() as c:
            row = c.execute(
                f"""
                SELECT * FROM {table}
                WHERE relation_id=? AND assessment_id=?
                """,
                (relation_id, assessment_id),
            ).fetchone()
        if row is None:
            raise KeyError(assessment_id)
        item = item_loader(row)
        verification = verifier(assessment_id)
        if not verification["ok"]:
            raise RuntimeError(
                ESCALATION_CLASSIFICATION_ERROR
                + ": source ladder assessment readback verification failed"
            )
        return {
            "domain": domain,
            "assessment_id": assessment_id,
            "event_id": item["event_id"],
            "actor_person_id": item.get("actor_person_id"),
            "target_person_id": item.get("target_person_id"),
            "source_tier": item["source_tier"],
            "semantic_schema": item["semantic_schema"],
            "selected_rung": item["selected_rung"],
            "semantic_class": item.get("semantic_class"),
            "status": item["status"],
            "source_manifest_sha256":
                item["source_manifest_sha256"],
            "assessment_fingerprint":
                item["assessment_fingerprint"],
        }

    @staticmethod
    def _escalation_source_tier(
        assessments: list[dict[str, Any]],
    ) -> str:
        rank = {"tier1": 1, "tier2": 2, "tier3": 3}
        tiers = [
            str(item.get("source_tier") or "").lower()
            for item in assessments
        ]
        if not tiers or any(tier not in rank for tier in tiers):
            return "unknown"
        return max(tiers, key=lambda tier: rank[tier])

    @staticmethod
    def _escalation_semantics_manifest(
        semantics: dict[str, Any],
    ) -> dict[str, Any]:
        if not isinstance(semantics, dict):
            raise ValueError(
                ESCALATION_CLASSIFICATION_ERROR
                + ": directionality_semantics must be an object"
            )
        allowed = {
            "independent_introduction",
            "volume_increase_only",
            "insufficient_comparison_evidence",
            "source_basis",
        }
        unknown = sorted(set(semantics) - allowed)
        if unknown:
            raise ValueError(
                ESCALATION_CLASSIFICATION_ERROR
                + ": unsupported directionality semantic(s): "
                + ",".join(unknown)
            )
        normalized: dict[str, Any] = {
            "independent_introduction": None,
            "volume_increase_only": False,
            "insufficient_comparison_evidence": False,
            "source_basis": None,
        }
        for key in (
            "independent_introduction",
            "volume_increase_only",
            "insufficient_comparison_evidence",
        ):
            if key not in semantics:
                continue
            value = semantics[key]
            if value is None:
                continue
            if not isinstance(value, bool):
                raise ValueError(
                    ESCALATION_CLASSIFICATION_ERROR
                    + f": {key} must be boolean"
                )
            normalized[key] = value
        if "source_basis" in semantics:
            basis = _clean(semantics.get("source_basis"), 2000)
            normalized["source_basis"] = basis or None
        return normalized

    def _escalation_projection(
        self,
        *,
        relation_id: str,
        prior_assessment_id: str,
        current_assessment_id: str,
        directionality_semantics: dict[str, Any],
    ) -> tuple[
        str,
        dict[str, Any],
        dict[str, Any],
        str,
        str | None,
        int | None,
        int | None,
        str,
        str,
        dict[str, Any],
        dict[str, Any],
    ]:
        relation = self.get_relation(relation_id)
        participants = {
            str(relation["person_a_id"]),
            str(relation["person_b_id"]),
        }
        if prior_assessment_id == current_assessment_id:
            raise ValueError(
                ESCALATION_CLASSIFICATION_ERROR
                + ": prior and current assessments must be distinct"
            )
        prior = self._escalation_ladder_assessment(
            relation_id=relation_id,
            assessment_id=prior_assessment_id,
        )
        current = self._escalation_ladder_assessment(
            relation_id=relation_id,
            assessment_id=current_assessment_id,
        )
        normalized_semantics = (
            self._escalation_semantics_manifest(
                directionality_semantics
            )
        )
        source_tier = self._escalation_source_tier(
            [prior, current]
        )
        domain = (
            prior["domain"]
            if prior["domain"] == current["domain"]
            else "MIXED"
        )
        prior_rung = prior["selected_rung"]
        current_rung = current["selected_rung"]
        current_actor = (
            _clean(current.get("actor_person_id"), 300)
            or None
        )
        independent = normalized_semantics[
            "independent_introduction"
        ]
        volume_only = bool(
            normalized_semantics["volume_increase_only"]
        )
        unresolved = bool(
            normalized_semantics[
                "insufficient_comparison_evidence"
            ]
        )
        semantic_step = (
            domain in {"R", "S"}
            and prior_rung is not None
            and current_rung is not None
            and int(current_rung) > int(prior_rung)
        )

        if (
            semantic_step
            and volume_only
        ):
            escalation_state = "UNKNOWN"
            status = "UNKNOWN_CONFLICT"
            escalator_person_id = None
        elif unresolved:
            escalation_state = "UNKNOWN"
            status = "UNKNOWN_UNRESOLVED"
            escalator_person_id = None
        elif domain == "MIXED":
            escalation_state = "UNKNOWN"
            status = "UNKNOWN_INCOMPARABLE_DOMAIN"
            escalator_person_id = None
        elif prior_rung is None or current_rung is None:
            escalation_state = "UNKNOWN"
            status = "UNKNOWN_NO_DATA"
            escalator_person_id = None
        elif semantic_step and independent is True:
            if current_actor in participants:
                escalation_state = "ESCALATED"
                status = "CLASSIFIED"
                escalator_person_id = current_actor
            else:
                escalation_state = "UNKNOWN"
                status = "UNKNOWN_NO_DATA"
                escalator_person_id = None
        elif semantic_step and independent is None:
            escalation_state = "UNKNOWN"
            status = "UNKNOWN_NO_DATA"
            escalator_person_id = None
        else:
            escalation_state = "NOT_ESCALATED"
            status = "CLASSIFIED"
            escalator_person_id = None

        metadata = {
            "source_capability": "CAP-128",
            "source_contract_class": "EXPLICIT",
            "source_cluster": "C07",
            "work_type": "ENGINE",
            "owner": "ActionSensor/Directionality",
            "escalation_requires_semantic_class_step": True,
            "escalation_requires_independent_introduction": True,
            "volume_increase_alone_is_escalation": False,
            "message_count_increase_is_escalation": False,
            "duration_increase_is_escalation": False,
            "cross_domain_rungs_are_directly_comparable": False,
            "current_actor_is_escalator_only_on_positive_classification":
                True,
            "rung_semantics_recalibrated": False,
            "ladder_assessments_rewritten": False,
            "initiator_state_rewritten": False,
            "reinitiation_state_rewritten": False,
            "reciprocity_state_rewritten": False,
            "sustain_state_rewritten": False,
            "local_global_escalation_policy_written": False,
            "formal_selection_inferred": False,
            "consent_inferred": False,
            "source_evidence_mutated": False,
            "wall_state_mutated": False,
            "relationship_state_mutated": False,
            "live_lane_mutated": False,
            "historical_lane_mutated": False,
        }
        source_manifest = {
            "prior": prior,
            "current": current,
        }
        return (
            domain,
            prior,
            current,
            source_tier,
            escalator_person_id,
            prior_rung,
            current_rung,
            escalation_state,
            status,
            normalized_semantics,
            {
                "metadata": metadata,
                "source_manifest": source_manifest,
            },
        )

    @staticmethod
    def _escalation_source_manifest_sha256(
        *,
        relation_id: str,
        domain: str,
        prior_assessment_id: str,
        current_assessment_id: str,
        source_manifest: dict[str, Any],
        directionality_semantics: dict[str, Any],
        escalation_state: str,
        status: str,
    ) -> str:
        return hashlib.sha256(
            _json(
                {
                    "relation_id": relation_id,
                    "domain": domain,
                    "prior_assessment_id":
                        prior_assessment_id,
                    "current_assessment_id":
                        current_assessment_id,
                    "source_manifest": source_manifest,
                    "directionality_semantics":
                        directionality_semantics,
                    "escalation_state":
                        escalation_state,
                    "status": status,
                }
            ).encode("utf-8")
        ).hexdigest()

    @staticmethod
    def _escalation_classification_fingerprint(
        *,
        source_manifest_sha256: str,
        source_tier: str,
        escalator_person_id: str | None,
        prior_rung: int | None,
        current_rung: int | None,
        metadata: dict[str, Any],
    ) -> str:
        return hashlib.sha256(
            _json(
                {
                    "source_manifest_sha256":
                        source_manifest_sha256,
                    "source_tier": source_tier,
                    "escalator_person_id":
                        escalator_person_id,
                    "prior_rung": prior_rung,
                    "current_rung": current_rung,
                    "metadata": metadata,
                }
            ).encode("utf-8")
        ).hexdigest()

    def classify_escalation(
        self,
        *,
        relation_id: str,
        prior_assessment_id: str,
        current_assessment_id: str,
        directionality_semantics: dict[str, Any],
        note: str = "",
        actor: str = "system",
    ) -> dict[str, Any]:
        require_no_personal_rc_escalation(provenance=directionality_semantics)
        relation_id = _clean(relation_id, 300)
        prior_assessment_id = _clean(
            prior_assessment_id,
            300,
        )
        current_assessment_id = _clean(
            current_assessment_id,
            300,
        )
        if not relation_id:
            raise ValueError(
                ESCALATION_CLASSIFICATION_ERROR
                + ": relation_id is required"
            )
        if not prior_assessment_id or not current_assessment_id:
            raise ValueError(
                ESCALATION_CLASSIFICATION_ERROR
                + ": prior_assessment_id and current_assessment_id are required"
            )
        if not isinstance(directionality_semantics, dict):
            raise ValueError(
                ESCALATION_CLASSIFICATION_ERROR
                + ": directionality_semantics must be an object"
            )
        (
            domain,
            prior,
            current,
            source_tier,
            escalator_person_id,
            prior_rung,
            current_rung,
            escalation_state,
            status,
            normalized_semantics,
            projection,
        ) = self._escalation_projection(
            relation_id=relation_id,
            prior_assessment_id=prior_assessment_id,
            current_assessment_id=current_assessment_id,
            directionality_semantics=
                directionality_semantics,
        )
        source_manifest = projection["source_manifest"]
        metadata = projection["metadata"]
        source_manifest_sha256 = (
            self._escalation_source_manifest_sha256(
                relation_id=relation_id,
                domain=domain,
                prior_assessment_id=
                    prior_assessment_id,
                current_assessment_id=
                    current_assessment_id,
                source_manifest=source_manifest,
                directionality_semantics=
                    normalized_semantics,
                escalation_state=escalation_state,
                status=status,
            )
        )
        fingerprint = (
            self._escalation_classification_fingerprint(
                source_manifest_sha256=
                    source_manifest_sha256,
                source_tier=source_tier,
                escalator_person_id=
                    escalator_person_id,
                prior_rung=prior_rung,
                current_rung=current_rung,
                metadata=metadata,
            )
        )

        with self.connect() as c:
            rows = c.execute(
                """
                SELECT *
                FROM action_escalation_classifications
                WHERE classification_fingerprint=?
                ORDER BY created_at ASC
                """,
                (fingerprint,),
            ).fetchall()
        for row in rows:
            item = self._escalation_classification_item(
                row
            )
            verification = (
                self.verify_escalation_classification(
                    item["classification_id"]
                )
            )
            if not verification["ok"]:
                raise RuntimeError(
                    ESCALATION_CLASSIFICATION_ERROR
                    + ": existing escalation readback verification failed"
                )
            item["verification"] = verification
            item["deduplicated"] = True
            return item

        classification_id = (
            "rel-escalation-" + uuid.uuid4().hex
        )
        with self.connect() as c:
            c.execute(
                """
                INSERT INTO action_escalation_classifications(
                    classification_id,relation_id,domain,
                    prior_assessment_id,current_assessment_id,
                    prior_event_id,current_event_id,source_tier,
                    escalator_person_id,prior_rung,current_rung,
                    escalation_state,status,
                    directionality_semantics_json,
                    source_manifest_json,
                    source_manifest_sha256,
                    classification_fingerprint,note,
                    metadata_json,created_at
                ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                """,
                (
                    classification_id,
                    relation_id,
                    domain,
                    prior_assessment_id,
                    current_assessment_id,
                    prior["event_id"],
                    current["event_id"],
                    source_tier,
                    escalator_person_id,
                    prior_rung,
                    current_rung,
                    escalation_state,
                    status,
                    _json(normalized_semantics),
                    _json(source_manifest),
                    source_manifest_sha256,
                    fingerprint,
                    _clean(note, 8000),
                    _json(metadata),
                    now(),
                ),
            )
            self._audit(
                c,
                relation_id,
                "ESCALATION_CLASSIFIED",
                "action_directionality",
                classification_id,
                actor=actor,
                payload={
                    "schema":
                        ESCALATION_CLASSIFICATION_SCHEMA,
                    "domain": domain,
                    "prior_assessment_id":
                        prior_assessment_id,
                    "current_assessment_id":
                        current_assessment_id,
                    "prior_rung": prior_rung,
                    "current_rung": current_rung,
                    "escalator_person_id":
                        escalator_person_id,
                    "escalation_state":
                        escalation_state,
                    "status": status,
                    "source_tier": source_tier,
                    "volume_only_promoted": False,
                    "reinitiation_state_used": False,
                    "consent_inferred": False,
                },
            )
            row = c.execute(
                """
                SELECT *
                FROM action_escalation_classifications
                WHERE classification_id=?
                """,
                (classification_id,),
            ).fetchone()

        item = self._escalation_classification_item(row)
        verification = (
            self.verify_escalation_classification(
                classification_id
            )
        )
        if not verification["ok"]:
            raise RuntimeError(
                ESCALATION_CLASSIFICATION_ERROR
                + ": escalation readback verification failed"
            )
        item["verification"] = verification
        item["deduplicated"] = False
        return item

    def list_escalation_classifications(
        self,
        relation_id: str,
        *,
        limit: int = 200,
    ) -> list[dict[str, Any]]:
        relation_id = _clean(relation_id, 300)
        self.get_relation(relation_id)
        with self.connect() as c:
            rows = c.execute(
                """
                SELECT *
                FROM action_escalation_classifications
                WHERE relation_id=?
                ORDER BY created_at DESC
                LIMIT ?
                """,
                (
                    relation_id,
                    max(1, min(1000, int(limit))),
                ),
            ).fetchall()
        return [
            self._escalation_classification_item(row)
            for row in rows
        ]

    def verify_escalation_classification(
        self,
        classification_id: str,
    ) -> dict[str, Any]:
        classification_id = _clean(
            classification_id,
            300,
        )
        with self.connect() as c:
            row = c.execute(
                """
                SELECT *
                FROM action_escalation_classifications
                WHERE classification_id=?
                """,
                (classification_id,),
            ).fetchone()
        if row is None:
            return {
                "ok": False,
                "schema":
                    ESCALATION_CLASSIFICATION_SCHEMA,
                "errors": [
                    "missing_escalation_classification"
                ],
            }
        item = self._escalation_classification_item(
            row
        )
        errors: list[str] = []
        try:
            (
                expected_domain,
                expected_prior,
                expected_current,
                expected_source_tier,
                expected_escalator_person_id,
                expected_prior_rung,
                expected_current_rung,
                expected_state,
                expected_status,
                expected_semantics,
                expected_projection,
            ) = self._escalation_projection(
                relation_id=item["relation_id"],
                prior_assessment_id=
                    item["prior_assessment_id"],
                current_assessment_id=
                    item["current_assessment_id"],
                directionality_semantics=
                    item["directionality_semantics"],
            )
        except (KeyError, RuntimeError, ValueError) as exc:
            return {
                "ok": False,
                "schema":
                    ESCALATION_CLASSIFICATION_SCHEMA,
                "classification_id":
                    classification_id,
                "errors": [
                    "escalation_source_assessment_invalid"
                ],
                "detail": str(exc),
            }
        expected_source_manifest = (
            expected_projection["source_manifest"]
        )
        expected_metadata = (
            expected_projection["metadata"]
        )
        expected_hash = (
            self._escalation_source_manifest_sha256(
                relation_id=item["relation_id"],
                domain=expected_domain,
                prior_assessment_id=
                    item["prior_assessment_id"],
                current_assessment_id=
                    item["current_assessment_id"],
                source_manifest=
                    expected_source_manifest,
                directionality_semantics=
                    expected_semantics,
                escalation_state=expected_state,
                status=expected_status,
            )
        )
        checks = (
            (
                item["domain"],
                expected_domain,
                "escalation_domain_mismatch",
            ),
            (
                item["prior_event_id"],
                expected_prior["event_id"],
                "escalation_prior_event_mismatch",
            ),
            (
                item["current_event_id"],
                expected_current["event_id"],
                "escalation_current_event_mismatch",
            ),
            (
                item["source_tier"],
                expected_source_tier,
                "escalation_source_tier_mismatch",
            ),
            (
                item["escalator_person_id"],
                expected_escalator_person_id,
                "escalation_person_mismatch",
            ),
            (
                item["prior_rung"],
                expected_prior_rung,
                "escalation_prior_rung_mismatch",
            ),
            (
                item["current_rung"],
                expected_current_rung,
                "escalation_current_rung_mismatch",
            ),
            (
                item["escalation_state"],
                expected_state,
                "escalation_state_mismatch",
            ),
            (
                item["status"],
                expected_status,
                "escalation_status_mismatch",
            ),
            (
                item["directionality_semantics"],
                expected_semantics,
                "escalation_semantics_mismatch",
            ),
            (
                item["source_manifest"],
                expected_source_manifest,
                "escalation_source_manifest_mismatch",
            ),
            (
                item["metadata"],
                expected_metadata,
                "escalation_authority_boundary_mismatch",
            ),
            (
                item["source_manifest_sha256"],
                expected_hash,
                "escalation_source_manifest_hash_mismatch",
            ),
        )
        for actual, expected, error in checks:
            if actual != expected:
                errors.append(error)

        expected_fingerprint = (
            self._escalation_classification_fingerprint(
                source_manifest_sha256=expected_hash,
                source_tier=expected_source_tier,
                escalator_person_id=
                    expected_escalator_person_id,
                prior_rung=expected_prior_rung,
                current_rung=expected_current_rung,
                metadata=expected_metadata,
            )
        )
        if (
            item["classification_fingerprint"]
            != expected_fingerprint
        ):
            errors.append(
                "escalation_classification_fingerprint_mismatch"
            )

        return {
            "ok": not errors,
            "schema":
                ESCALATION_CLASSIFICATION_SCHEMA,
            "owner": "ActionSensor/Directionality",
            "classification_id": classification_id,
            "relation_id": item["relation_id"],
            "domain": item["domain"],
            "prior_rung": item["prior_rung"],
            "current_rung": item["current_rung"],
            "escalator_person_id":
                item["escalator_person_id"],
            "escalation_state":
                item["escalation_state"],
            "status": item["status"],
            "errors": errors,
            "authority": {
                "volume_increase_alone_is_escalation": False,
                "cross_domain_rungs_are_directly_comparable": False,
                "reinitiation_implies_escalation": False,
                "escalation_implies_consent": False,
                "escalation_implies_formal_selection": False,
                "source_evidence_mutated": False,
            },
        }

    @staticmethod
    def _receive_reciprocity_item(
        row: sqlite3.Row,
    ) -> dict[str, Any]:
        item = dict(row)
        item["receive_semantics"] = _decode(
            item.pop("receive_semantics_json"),
            {},
        )
        item["source_manifest"] = _decode(
            item.pop("source_manifest_json"),
            {},
        )
        item["metadata"] = _decode(
            item.pop("metadata_json"),
            {},
        )
        item["reciprocity_code"] = (
            "RC" + str(item["reciprocity_level"])
            if item["reciprocity_level"] is not None
            else None
        )
        item["schema"] = RECEIVE_RECIPROCITY_SCHEMA
        item["owner"] = "ActionSensor/ResponseSemantics"
        return item

    @staticmethod
    def _receive_semantics_manifest(
        semantics: dict[str, Any],
    ) -> dict[str, Any]:
        if not isinstance(semantics, dict):
            raise ValueError(
                RECEIVE_RECIPROCITY_ERROR
                + ": receive_semantics must be an object"
            )
        allowed = {
            "response_targeted_to_probe",
            "warm_lower_intensity_reply",
            "branch_preserved_with_downshift",
            "explicit_non_rejection",
            "seen_no_reply_no_immediate_rejection",
            "explicit_rejection",
            "source_basis",
        }
        unknown = sorted(set(semantics) - allowed)
        if unknown:
            raise ValueError(
                RECEIVE_RECIPROCITY_ERROR
                + ": unsupported receive semantic(s): "
                + ",".join(unknown)
            )
        normalized: dict[str, Any] = {
            "response_targeted_to_probe": None,
            "warm_lower_intensity_reply": False,
            "branch_preserved_with_downshift": False,
            "explicit_non_rejection": False,
            "seen_no_reply_no_immediate_rejection": False,
            "explicit_rejection": False,
            "source_basis": None,
        }
        for key in (
            "response_targeted_to_probe",
            "warm_lower_intensity_reply",
            "branch_preserved_with_downshift",
            "explicit_non_rejection",
            "seen_no_reply_no_immediate_rejection",
            "explicit_rejection",
        ):
            if key not in semantics:
                continue
            value = semantics[key]
            if value is None:
                continue
            if not isinstance(value, bool):
                raise ValueError(
                    RECEIVE_RECIPROCITY_ERROR
                    + f": {key} must be boolean"
                )
            normalized[key] = value
        if "source_basis" in semantics:
            basis = _clean(semantics.get("source_basis"), 2000)
            normalized["source_basis"] = basis or None
        return normalized

    def _receive_reciprocity_source(
        self,
        *,
        relation_id: str,
        reciprocity_classification_id: str,
    ) -> dict[str, Any]:
        classification_id = _clean(
            reciprocity_classification_id,
            300,
        )
        if not classification_id:
            raise ValueError(
                RECEIVE_RECIPROCITY_ERROR
                + ": reciprocity_classification_id is required"
            )
        with self.connect() as c:
            row = c.execute(
                """
                SELECT * FROM action_reciprocity_classifications
                WHERE relation_id=? AND classification_id=?
                """,
                (relation_id, classification_id),
            ).fetchone()
        if row is None:
            raise KeyError(classification_id)
        item = self._reciprocity_classification_item(row)
        verification = self.verify_reciprocity_classification(
            classification_id
        )
        if not verification["ok"]:
            raise RuntimeError(
                RECEIVE_RECIPROCITY_ERROR
                + ": source reciprocity readback verification failed"
            )
        return {
            "classification_id": classification_id,
            "probe_event_id": item["probe_event_id"],
            "response_event_id": item["response_event_id"],
            "source_tier": item["source_tier"],
            "probe_actor_person_id":
                item["probe_actor_person_id"],
            "response_actor_person_id":
                item["response_actor_person_id"],
            "feature_manifest": item["feature_manifest"],
            "matched_levels": item["matched_levels"],
            "reciprocity_level":
                item["reciprocity_level"],
            "reciprocity_code": item["reciprocity_code"],
            "semantic_class": item["semantic_class"],
            "status": item["status"],
            "source_manifest":
                item["source_manifest"],
            "source_manifest_sha256":
                item["source_manifest_sha256"],
            "classification_fingerprint":
                item["classification_fingerprint"],
        }

    def _receive_reciprocity_projection(
        self,
        *,
        relation_id: str,
        reciprocity_classification_id: str,
        receive_semantics: dict[str, Any],
    ) -> tuple[
        dict[str, Any],
        str,
        str,
        str,
        str,
        dict[str, Any],
        dict[str, Any],
    ]:
        self.get_relation(relation_id)
        source = self._receive_reciprocity_source(
            relation_id=relation_id,
            reciprocity_classification_id=
                reciprocity_classification_id,
        )
        semantics = self._receive_semantics_manifest(
            receive_semantics
        )
        response_present = bool(source["response_event_id"])
        targeted = semantics["response_targeted_to_probe"]
        warm_lower = bool(
            semantics["warm_lower_intensity_reply"]
        )
        downshift = bool(
            semantics["branch_preserved_with_downshift"]
        )
        non_rejection = bool(
            semantics["explicit_non_rejection"]
        )
        seen_no_reply = bool(
            semantics[
                "seen_no_reply_no_immediate_rejection"
            ]
        )
        rejection = bool(
            semantics["explicit_rejection"]
        )
        positive_receive = warm_lower or downshift

        if positive_receive and not response_present:
            raise ValueError(
                RECEIVE_RECIPROCITY_ERROR
                + ": response-based receive semantics require a response event"
            )

        receive_conflict = bool(
            rejection
            and (
                positive_receive
                or non_rejection
                or seen_no_reply
            )
        )
        seen_reply_conflict = bool(
            seen_no_reply and response_present
        )

        if receive_conflict or seen_reply_conflict:
            receive_state = "UNKNOWN"
            status = "UNKNOWN_CONFLICT"
        elif rejection:
            receive_state = "NOT_RECEIVED"
            status = "CLASSIFIED"
        elif positive_receive and targeted is True:
            receive_state = "RECEIVED_OPEN"
            status = "CLASSIFIED"
        elif positive_receive and targeted is not True:
            receive_state = "UNKNOWN"
            status = (
                "UNKNOWN_TARGETING"
                if targeted is False
                else "UNKNOWN_NO_DATA"
            )
        elif non_rejection or seen_no_reply:
            receive_state = "NON_REJECTION_ONLY"
            status = "CLASSIFIED"
        else:
            receive_state = "UNKNOWN"
            status = "UNKNOWN_NO_DATA"

        matched_levels: set[int] = set()
        for value in source["matched_levels"]:
            if isinstance(value, int):
                matched_levels.add(int(value))
                continue
            text = str(value).strip().upper()
            if text.startswith("RC") and text[2:].isdigit():
                matched_levels.add(int(text[2:]))
            elif text.isdigit():
                matched_levels.add(int(text))
        if (
            source["status"] == "CLASSIFIED"
            and 4 in matched_levels
        ):
            same_code_state = (
                "SAME_CODE_RECIPROCITY_ESTABLISHED"
            )
        elif (
            source["status"] == "UNKNOWN_CONFLICT"
            and 4 in matched_levels
        ):
            same_code_state = "UNKNOWN_CONFLICT"
        else:
            same_code_state = (
                "SAME_CODE_RECIPROCITY_NOT_ESTABLISHED"
            )

        if status.startswith("UNKNOWN"):
            distinction = "UNKNOWN"
        elif receive_state == "RECEIVED_OPEN" and (
            same_code_state
            == "SAME_CODE_RECIPROCITY_ESTABLISHED"
        ):
            distinction = (
                "RECEIVE_AND_SAME_CODE_RECIPROCITY"
            )
        elif receive_state == "RECEIVED_OPEN":
            distinction = (
                "RECEIVE_WITHOUT_SAME_CODE_RECIPROCITY"
            )
        elif receive_state == "NON_REJECTION_ONLY":
            distinction = (
                "NON_REJECTION_WITHOUT_RECIPROCITY"
            )
        elif receive_state == "NOT_RECEIVED":
            distinction = "NOT_RECEIVED"
        else:
            distinction = "UNKNOWN"

        metadata = {
            "source_capability": "CAP-129",
            "source_contract_class": "EXPLICIT",
            "source_cluster":
                "C07 + repeated corrections",
            "work_type": "ENGINE",
            "owner": "ActionSensor/ResponseSemantics",
            "receive_non_rejection_is_same_code_reciprocity":
                False,
            "warm_lower_intensity_reply_is_same_code_reciprocity":
                False,
            "branch_preserved_with_downshift_is_same_code_reciprocity":
                False,
            "seen_no_reply_is_same_code_reciprocity": False,
            "same_code_requires_explicit_rc4_support": True,
            "rc5_alone_is_same_code_reciprocity": False,
            "response_occurrence_alone_establishes_receive":
                False,
            "targeting_required_for_response_based_receive":
                True,
            "receive_frontier_mutated": False,
            "reciprocity_classification_mutated": False,
            "escalation_permission_inferred": False,
            "formal_selection_inferred": False,
            "consent_inferred": False,
            "source_evidence_mutated": False,
            "wall_state_mutated": False,
            "relationship_state_mutated": False,
            "live_lane_mutated": False,
            "historical_lane_mutated": False,
        }
        source_manifest = {
            "reciprocity": source,
        }
        return (
            source,
            receive_state,
            same_code_state,
            distinction,
            status,
            semantics,
            {
                "metadata": metadata,
                "source_manifest": source_manifest,
            },
        )

    @staticmethod
    def _receive_reciprocity_source_manifest_sha256(
        *,
        relation_id: str,
        reciprocity_classification_id: str,
        receive_semantics: dict[str, Any],
        source_manifest: dict[str, Any],
        receive_state: str,
        same_code_reciprocity_state: str,
        distinction: str,
        status: str,
    ) -> str:
        return hashlib.sha256(
            _json(
                {
                    "relation_id": relation_id,
                    "reciprocity_classification_id":
                        reciprocity_classification_id,
                    "receive_semantics":
                        receive_semantics,
                    "source_manifest": source_manifest,
                    "receive_state": receive_state,
                    "same_code_reciprocity_state":
                        same_code_reciprocity_state,
                    "distinction": distinction,
                    "status": status,
                }
            ).encode("utf-8")
        ).hexdigest()

    @staticmethod
    def _receive_reciprocity_fingerprint(
        *,
        source_manifest_sha256: str,
        source_tier: str,
        reciprocity_level: int | None,
        metadata: dict[str, Any],
    ) -> str:
        return hashlib.sha256(
            _json(
                {
                    "source_manifest_sha256":
                        source_manifest_sha256,
                    "source_tier": source_tier,
                    "reciprocity_level":
                        reciprocity_level,
                    "metadata": metadata,
                }
            ).encode("utf-8")
        ).hexdigest()

    def classify_receive_reciprocity(
        self,
        *,
        relation_id: str,
        reciprocity_classification_id: str,
        receive_semantics: dict[str, Any],
        note: str = "",
        actor: str = "system",
    ) -> dict[str, Any]:
        require_no_personal_high_r_reciprocity(provenance=receive_semantics)
        relation_id = _clean(relation_id, 300)
        if not relation_id:
            raise ValueError(
                RECEIVE_RECIPROCITY_ERROR
                + ": relation_id is required"
            )
        if not isinstance(receive_semantics, dict):
            raise ValueError(
                RECEIVE_RECIPROCITY_ERROR
                + ": receive_semantics must be an object"
            )
        (
            source,
            receive_state,
            same_code_state,
            distinction,
            status,
            normalized_semantics,
            projection,
        ) = self._receive_reciprocity_projection(
            relation_id=relation_id,
            reciprocity_classification_id=
                reciprocity_classification_id,
            receive_semantics=receive_semantics,
        )
        source_manifest = projection["source_manifest"]
        metadata = projection["metadata"]
        source_hash = (
            self._receive_reciprocity_source_manifest_sha256(
                relation_id=relation_id,
                reciprocity_classification_id=
                    source["classification_id"],
                receive_semantics=
                    normalized_semantics,
                source_manifest=source_manifest,
                receive_state=receive_state,
                same_code_reciprocity_state=
                    same_code_state,
                distinction=distinction,
                status=status,
            )
        )
        fingerprint = (
            self._receive_reciprocity_fingerprint(
                source_manifest_sha256=source_hash,
                source_tier=source["source_tier"],
                reciprocity_level=
                    source["reciprocity_level"],
                metadata=metadata,
            )
        )

        with self.connect() as c:
            rows = c.execute(
                """
                SELECT *
                FROM action_receive_reciprocity_distinctions
                WHERE distinction_fingerprint=?
                ORDER BY created_at ASC
                """,
                (fingerprint,),
            ).fetchall()
        for row in rows:
            item = self._receive_reciprocity_item(row)
            verification = (
                self.verify_receive_reciprocity_distinction(
                    item["distinction_id"]
                )
            )
            if not verification["ok"]:
                raise RuntimeError(
                    RECEIVE_RECIPROCITY_ERROR
                    + ": existing distinction readback verification failed"
                )
            item["verification"] = verification
            item["deduplicated"] = True
            return item

        distinction_id = (
            "rel-receive-recip-" + uuid.uuid4().hex
        )
        with self.connect() as c:
            c.execute(
                """
                INSERT INTO action_receive_reciprocity_distinctions(
                    distinction_id,relation_id,
                    reciprocity_classification_id,
                    probe_event_id,response_event_id,
                    source_tier,receive_state,
                    same_code_reciprocity_state,
                    distinction,status,reciprocity_level,
                    receive_semantics_json,source_manifest_json,
                    source_manifest_sha256,
                    distinction_fingerprint,note,
                    metadata_json,created_at
                ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                """,
                (
                    distinction_id,
                    relation_id,
                    source["classification_id"],
                    source["probe_event_id"],
                    source["response_event_id"],
                    source["source_tier"],
                    receive_state,
                    same_code_state,
                    distinction,
                    status,
                    source["reciprocity_level"],
                    _json(normalized_semantics),
                    _json(source_manifest),
                    source_hash,
                    fingerprint,
                    _clean(note, 8000),
                    _json(metadata),
                    now(),
                ),
            )
            self._audit(
                c,
                relation_id,
                "RECEIVE_RECIPROCITY_DISTINGUISHED",
                "action_response_semantics",
                distinction_id,
                actor=actor,
                payload={
                    "schema": RECEIVE_RECIPROCITY_SCHEMA,
                    "reciprocity_classification_id":
                        source["classification_id"],
                    "probe_event_id":
                        source["probe_event_id"],
                    "response_event_id":
                        source["response_event_id"],
                    "receive_state": receive_state,
                    "same_code_reciprocity_state":
                        same_code_state,
                    "distinction": distinction,
                    "status": status,
                    "receive_frontier_written": False,
                    "escalation_permission_inferred": False,
                    "consent_inferred": False,
                },
            )
            row = c.execute(
                """
                SELECT *
                FROM action_receive_reciprocity_distinctions
                WHERE distinction_id=?
                """,
                (distinction_id,),
            ).fetchone()

        item = self._receive_reciprocity_item(row)
        verification = (
            self.verify_receive_reciprocity_distinction(
                distinction_id
            )
        )
        if not verification["ok"]:
            raise RuntimeError(
                RECEIVE_RECIPROCITY_ERROR
                + ": distinction readback verification failed"
            )
        item["verification"] = verification
        item["deduplicated"] = False
        return item

    def list_receive_reciprocity_distinctions(
        self,
        relation_id: str,
        *,
        limit: int = 200,
    ) -> list[dict[str, Any]]:
        relation_id = _clean(relation_id, 300)
        self.get_relation(relation_id)
        with self.connect() as c:
            rows = c.execute(
                """
                SELECT *
                FROM action_receive_reciprocity_distinctions
                WHERE relation_id=?
                ORDER BY created_at DESC
                LIMIT ?
                """,
                (
                    relation_id,
                    max(1, min(1000, int(limit))),
                ),
            ).fetchall()
        return [
            self._receive_reciprocity_item(row)
            for row in rows
        ]

    def verify_receive_reciprocity_distinction(
        self,
        distinction_id: str,
    ) -> dict[str, Any]:
        distinction_id = _clean(distinction_id, 300)
        with self.connect() as c:
            row = c.execute(
                """
                SELECT *
                FROM action_receive_reciprocity_distinctions
                WHERE distinction_id=?
                """,
                (distinction_id,),
            ).fetchone()
        if row is None:
            return {
                "ok": False,
                "schema": RECEIVE_RECIPROCITY_SCHEMA,
                "errors": [
                    "missing_receive_reciprocity_distinction"
                ],
            }
        item = self._receive_reciprocity_item(row)
        errors: list[str] = []
        try:
            (
                expected_source,
                expected_receive_state,
                expected_same_code_state,
                expected_distinction,
                expected_status,
                expected_semantics,
                expected_projection,
            ) = self._receive_reciprocity_projection(
                relation_id=item["relation_id"],
                reciprocity_classification_id=
                    item["reciprocity_classification_id"],
                receive_semantics=
                    item["receive_semantics"],
            )
        except (KeyError, RuntimeError, ValueError) as exc:
            return {
                "ok": False,
                "schema": RECEIVE_RECIPROCITY_SCHEMA,
                "distinction_id": distinction_id,
                "errors": [
                    "receive_reciprocity_source_invalid"
                ],
                "detail": str(exc),
            }
        expected_manifest = (
            expected_projection["source_manifest"]
        )
        expected_metadata = (
            expected_projection["metadata"]
        )
        expected_hash = (
            self._receive_reciprocity_source_manifest_sha256(
                relation_id=item["relation_id"],
                reciprocity_classification_id=
                    expected_source["classification_id"],
                receive_semantics=
                    expected_semantics,
                source_manifest=expected_manifest,
                receive_state=
                    expected_receive_state,
                same_code_reciprocity_state=
                    expected_same_code_state,
                distinction=expected_distinction,
                status=expected_status,
            )
        )
        checks = (
            (
                item["probe_event_id"],
                expected_source["probe_event_id"],
                "receive_probe_event_mismatch",
            ),
            (
                item["response_event_id"],
                expected_source["response_event_id"],
                "receive_response_event_mismatch",
            ),
            (
                item["source_tier"],
                expected_source["source_tier"],
                "receive_source_tier_mismatch",
            ),
            (
                item["receive_state"],
                expected_receive_state,
                "receive_state_mismatch",
            ),
            (
                item["same_code_reciprocity_state"],
                expected_same_code_state,
                "same_code_reciprocity_state_mismatch",
            ),
            (
                item["distinction"],
                expected_distinction,
                "receive_reciprocity_distinction_mismatch",
            ),
            (
                item["status"],
                expected_status,
                "receive_reciprocity_status_mismatch",
            ),
            (
                item["reciprocity_level"],
                expected_source["reciprocity_level"],
                "receive_reciprocity_level_mismatch",
            ),
            (
                item["receive_semantics"],
                expected_semantics,
                "receive_semantics_mismatch",
            ),
            (
                item["source_manifest"],
                expected_manifest,
                "receive_source_manifest_mismatch",
            ),
            (
                item["metadata"],
                expected_metadata,
                "receive_authority_boundary_mismatch",
            ),
            (
                item["source_manifest_sha256"],
                expected_hash,
                "receive_source_manifest_hash_mismatch",
            ),
        )
        for actual, expected, error in checks:
            if actual != expected:
                errors.append(error)

        expected_fingerprint = (
            self._receive_reciprocity_fingerprint(
                source_manifest_sha256=expected_hash,
                source_tier=expected_source["source_tier"],
                reciprocity_level=
                    expected_source["reciprocity_level"],
                metadata=expected_metadata,
            )
        )
        if (
            item["distinction_fingerprint"]
            != expected_fingerprint
        ):
            errors.append(
                "receive_reciprocity_fingerprint_mismatch"
            )

        return {
            "ok": not errors,
            "schema": RECEIVE_RECIPROCITY_SCHEMA,
            "owner": "ActionSensor/ResponseSemantics",
            "distinction_id": distinction_id,
            "relation_id": item["relation_id"],
            "receive_state": item["receive_state"],
            "same_code_reciprocity_state":
                item["same_code_reciprocity_state"],
            "distinction": item["distinction"],
            "status": item["status"],
            "errors": errors,
            "authority": {
                "receive_non_rejection_is_same_code_reciprocity":
                    False,
                "receive_frontier_mutated": False,
                "escalation_permission_inferred": False,
                "formal_selection_inferred": False,
                "consent_inferred": False,
                "source_evidence_mutated": False,
            },
        }

    @staticmethod
    def _receive_frontier_item(
        row: sqlite3.Row,
    ) -> dict[str, Any]:
        item = dict(row)
        item["history"] = _decode(
            item.pop("history_json"),
            [],
        )
        item["history_manifest"] = _decode(
            item.pop("history_manifest_json"),
            [],
        )
        item["metadata"] = _decode(
            item.pop("metadata_json"),
            {},
        )
        item["frontier_rung_code"] = (
            item["domain"] + str(item["frontier_rung"])
            if item["frontier_rung"] is not None
            and item["domain"] in {"R", "S"}
            else None
        )
        item["schema"] = RECEIVE_FRONTIER_SCHEMA
        item["owner"] = "ActionSensor/Frontier"
        return item

    @staticmethod
    def _receive_frontier_history(
        history: list[dict[str, Any]],
    ) -> list[dict[str, str]]:
        if not isinstance(history, list) or not history:
            raise ValueError(
                RECEIVE_FRONTIER_ERROR
                + ": action_history must be a non-empty list"
            )
        normalized: list[dict[str, str]] = []
        seen: set[tuple[str, str]] = set()
        for raw in history:
            if not isinstance(raw, dict):
                raise ValueError(
                    RECEIVE_FRONTIER_ERROR
                    + ": each action_history item must be an object"
                )
            allowed = {
                "receive_reciprocity_distinction_id",
                "action_assessment_id",
            }
            unknown = sorted(set(raw) - allowed)
            if unknown:
                raise ValueError(
                    RECEIVE_FRONTIER_ERROR
                    + ": unsupported action_history field(s): "
                    + ",".join(unknown)
                )
            distinction_id = _clean(
                raw.get(
                    "receive_reciprocity_distinction_id"
                ),
                300,
            )
            assessment_id = _clean(
                raw.get("action_assessment_id"),
                300,
            )
            if not distinction_id or not assessment_id:
                raise ValueError(
                    RECEIVE_FRONTIER_ERROR
                    + ": action_history requires distinction and assessment ids"
                )
            key = (distinction_id, assessment_id)
            if key in seen:
                raise ValueError(
                    RECEIVE_FRONTIER_ERROR
                    + ": duplicate action_history pair"
                )
            seen.add(key)
            normalized.append(
                {
                    "receive_reciprocity_distinction_id":
                        distinction_id,
                    "action_assessment_id":
                        assessment_id,
                }
            )
        return normalized

    def _receive_frontier_history_item(
        self,
        *,
        relation_id: str,
        item: dict[str, str],
        ordinal: int,
    ) -> dict[str, Any]:
        distinction_id = item[
            "receive_reciprocity_distinction_id"
        ]
        assessment_id = item["action_assessment_id"]

        with self.connect() as c:
            row = c.execute(
                """
                SELECT *
                FROM action_receive_reciprocity_distinctions
                WHERE relation_id=? AND distinction_id=?
                """,
                (relation_id, distinction_id),
            ).fetchone()
        if row is None:
            raise KeyError(distinction_id)
        distinction = self._receive_reciprocity_item(row)
        verification = (
            self.verify_receive_reciprocity_distinction(
                distinction_id
            )
        )
        if not verification["ok"]:
            raise RuntimeError(
                RECEIVE_FRONTIER_ERROR
                + ": source receive distinction readback verification failed"
            )

        assessment = self._escalation_ladder_assessment(
            relation_id=relation_id,
            assessment_id=assessment_id,
        )
        if (
            assessment["event_id"]
            != distinction["probe_event_id"]
        ):
            raise ValueError(
                RECEIVE_FRONTIER_ERROR
                + ": action assessment must classify the distinction probe event"
            )

        receiver_person_id = (
            _clean(assessment.get("target_person_id"), 300)
            or None
        )
        if not receiver_person_id:
            raise ValueError(
                RECEIVE_FRONTIER_ERROR
                + ": governed probe assessment must identify receiver target"
            )
        relation = self.get_relation(relation_id)
        participants = {
            str(relation["person_a_id"]),
            str(relation["person_b_id"]),
        }
        if receiver_person_id not in participants:
            raise ValueError(
                RECEIVE_FRONTIER_ERROR
                + ": receiver target must be a relation participant"
            )

        reciprocity_manifest = (
            distinction["source_manifest"].get(
                "reciprocity",
                {},
            )
            if isinstance(
                distinction.get("source_manifest"),
                dict,
            )
            else {}
        )
        response_actor = _clean(
            reciprocity_manifest.get(
                "response_actor_person_id"
            ),
            300,
        ) or None
        if (
            distinction["receive_state"] == "RECEIVED_OPEN"
            and response_actor
            and response_actor != receiver_person_id
        ):
            raise ValueError(
                RECEIVE_FRONTIER_ERROR
                + ": positive receive response actor must match probe receiver"
            )

        return {
            "ordinal": int(ordinal),
            "receive_reciprocity_distinction_id":
                distinction_id,
            "action_assessment_id": assessment_id,
            "probe_event_id":
                distinction["probe_event_id"],
            "response_event_id":
                distinction["response_event_id"],
            "receiver_person_id": receiver_person_id,
            "domain": assessment["domain"],
            "selected_rung":
                assessment["selected_rung"],
            "semantic_class":
                assessment["semantic_class"],
            "action_status": assessment["status"],
            "receive_state":
                distinction["receive_state"],
            "receive_status": distinction["status"],
            "same_code_reciprocity_state":
                distinction[
                    "same_code_reciprocity_state"
                ],
            "source_tier":
                distinction["source_tier"],
            "action_source_tier":
                assessment["source_tier"],
            "action_source_manifest_sha256":
                assessment[
                    "source_manifest_sha256"
                ],
            "action_assessment_fingerprint":
                assessment[
                    "assessment_fingerprint"
                ],
            "receive_source_manifest_sha256":
                distinction[
                    "source_manifest_sha256"
                ],
            "receive_distinction_fingerprint":
                distinction[
                    "distinction_fingerprint"
                ],
        }

    @staticmethod
    def _receive_frontier_source_tier(
        manifests: list[dict[str, Any]],
    ) -> str:
        rank = {"tier1": 1, "tier2": 2, "tier3": 3}
        tiers: list[str] = []
        for item in manifests:
            for key in ("source_tier", "action_source_tier"):
                tier = str(item.get(key) or "").lower()
                if tier:
                    tiers.append(tier)
        if not tiers or any(tier not in rank for tier in tiers):
            return "unknown"
        return max(tiers, key=lambda tier: rank[tier])

    def _receive_frontier_projection(
        self,
        *,
        relation_id: str,
        action_history: list[dict[str, Any]],
    ) -> tuple[
        list[dict[str, str]],
        list[dict[str, Any]],
        str,
        str,
        str,
        int | None,
        str | None,
        str,
        str,
        dict[str, Any],
    ]:
        relation_id = _clean(relation_id, 300)
        if not relation_id:
            raise ValueError(
                RECEIVE_FRONTIER_ERROR
                + ": relation_id is required"
            )
        self.get_relation(relation_id)
        normalized_history = self._receive_frontier_history(
            action_history
        )
        manifests = [
            self._receive_frontier_history_item(
                relation_id=relation_id,
                item=item,
                ordinal=index,
            )
            for index, item in enumerate(
                normalized_history,
                start=1,
            )
        ]
        receivers = {
            item["receiver_person_id"]
            for item in manifests
        }
        domains = {
            item["domain"]
            for item in manifests
        }
        if len(receivers) != 1:
            raise ValueError(
                RECEIVE_FRONTIER_ERROR
                + ": action_history must describe one receiver"
            )
        if len(domains) != 1:
            raise ValueError(
                RECEIVE_FRONTIER_ERROR
                + ": action_history must describe one R or S domain"
            )
        receiver_person_id = next(iter(receivers))
        domain = next(iter(domains))
        if domain not in {"R", "S"}:
            raise ValueError(
                RECEIVE_FRONTIER_ERROR
                + ": action_history domain must be R or S"
            )

        confirmed = [
            item
            for item in manifests
            if item["receive_state"] == "RECEIVED_OPEN"
            and item["receive_status"] == "CLASSIFIED"
            and item["selected_rung"] is not None
            and item["action_status"] == "CLASSIFIED"
        ]
        frontier_rung = (
            max(int(item["selected_rung"]) for item in confirmed)
            if confirmed
            else None
        )
        frontier_semantic_class = None
        if frontier_rung is not None:
            top = next(
                item
                for item in confirmed
                if int(item["selected_rung"]) == frontier_rung
            )
            frontier_semantic_class = top["semantic_class"]

        unresolved_above = False
        unresolved_any = False
        for item in manifests:
            receive_unknown = str(
                item["receive_status"]
            ).startswith("UNKNOWN")
            positive_without_rung = (
                item["receive_state"] == "RECEIVED_OPEN"
                and (
                    item["selected_rung"] is None
                    or item["action_status"] != "CLASSIFIED"
                )
            )
            if receive_unknown or positive_without_rung:
                unresolved_any = True
                rung = item["selected_rung"]
                if (
                    rung is None
                    or frontier_rung is None
                    or int(rung) > frontier_rung
                ):
                    unresolved_above = True

        if frontier_rung is not None and not unresolved_above:
            status = "CONFIRMED"
            frontier_state = (
                domain + str(frontier_rung)
            )
        elif frontier_rung is not None:
            status = "UNKNOWN_UNRESOLVED"
            frontier_state = (
                domain + str(frontier_rung)
            )
        elif unresolved_any:
            status = "UNKNOWN_UNRESOLVED"
            frontier_state = "UNKNOWN"
        else:
            status = "UNKNOWN_NO_DATA"
            frontier_state = "UNKNOWN"

        source_tier = self._receive_frontier_source_tier(
            manifests
        )
        metadata = {
            "source_capability": "CAP-130",
            "source_contract_class":
                "REPEATED-BEHAVIOR",
            "source_cluster": "C07",
            "work_type": "STATE MODEL",
            "owner": "ActionSensor/Frontier",
            "frontier_definition":
                "highest governed action rung positively received/opened by the receiver in supplied verified history",
            "same_code_reciprocity_required": False,
            "non_rejection_advances_frontier": False,
            "not_received_lowers_frontier": False,
            "unknown_history_erases_confirmed_lower_bound":
                False,
            "unresolved_above_confirmed_frontier":
                unresolved_above,
            "frontier_rung_is_confirmed_lower_bound":
                bool(
                    frontier_rung is not None
                    and status == "UNKNOWN_UNRESOLVED"
                ),
            "history_order_preserved": True,
            "classifier_reorders_history": False,
            "receive_frontier_is_expressive_frontier":
                False,
            "receive_frontier_is_reciprocity_frontier":
                False,
            "frontier_is_consent": False,
            "frontier_grants_escalation_permission": False,
            "frontier_is_recommendation_to_probe": False,
            "frontier_is_formal_selection": False,
            "threshold_calibration_performed": False,
            "source_evidence_mutated": False,
            "reciprocity_state_mutated": False,
            "wall_state_mutated": False,
            "relationship_state_mutated": False,
            "live_lane_mutated": False,
            "historical_lane_mutated": False,
        }
        return (
            normalized_history,
            manifests,
            receiver_person_id,
            domain,
            source_tier,
            frontier_rung,
            frontier_semantic_class,
            frontier_state,
            status,
            metadata,
        )

    @staticmethod
    def _receive_frontier_source_manifest_sha256(
        *,
        relation_id: str,
        receiver_person_id: str,
        domain: str,
        history: list[dict[str, str]],
        history_manifest: list[dict[str, Any]],
        frontier_rung: int | None,
        frontier_state: str,
        status: str,
    ) -> str:
        return hashlib.sha256(
            _json(
                {
                    "relation_id": relation_id,
                    "receiver_person_id":
                        receiver_person_id,
                    "domain": domain,
                    "history": history,
                    "history_manifest":
                        history_manifest,
                    "frontier_rung": frontier_rung,
                    "frontier_state": frontier_state,
                    "status": status,
                }
            ).encode("utf-8")
        ).hexdigest()

    @staticmethod
    def _receive_frontier_fingerprint(
        *,
        source_manifest_sha256: str,
        source_tier: str,
        frontier_semantic_class: str | None,
        metadata: dict[str, Any],
    ) -> str:
        return hashlib.sha256(
            _json(
                {
                    "source_manifest_sha256":
                        source_manifest_sha256,
                    "source_tier": source_tier,
                    "frontier_semantic_class":
                        frontier_semantic_class,
                    "metadata": metadata,
                }
            ).encode("utf-8")
        ).hexdigest()

    def classify_receive_frontier(
        self,
        *,
        relation_id: str,
        action_history: list[dict[str, Any]],
        note: str = "",
        actor: str = "system",
    ) -> dict[str, Any]:
        if isinstance(action_history, list):
            for item in action_history:
                require_no_personal_r9_choice_topic(provenance=item)
                require_no_personal_r8_adjacency(provenance=item)
                require_no_personal_receive_frontier(provenance=item)
        relation_id = _clean(relation_id, 300)
        (
            normalized_history,
            history_manifest,
            receiver_person_id,
            domain,
            source_tier,
            frontier_rung,
            frontier_semantic_class,
            frontier_state,
            status,
            metadata,
        ) = self._receive_frontier_projection(
            relation_id=relation_id,
            action_history=action_history,
        )
        source_hash = (
            self._receive_frontier_source_manifest_sha256(
                relation_id=relation_id,
                receiver_person_id=receiver_person_id,
                domain=domain,
                history=normalized_history,
                history_manifest=history_manifest,
                frontier_rung=frontier_rung,
                frontier_state=frontier_state,
                status=status,
            )
        )
        fingerprint = (
            self._receive_frontier_fingerprint(
                source_manifest_sha256=source_hash,
                source_tier=source_tier,
                frontier_semantic_class=
                    frontier_semantic_class,
                metadata=metadata,
            )
        )

        with self.connect() as c:
            rows = c.execute(
                """
                SELECT * FROM action_receive_frontiers
                WHERE frontier_fingerprint=?
                ORDER BY created_at ASC
                """,
                (fingerprint,),
            ).fetchall()
        for row in rows:
            item = self._receive_frontier_item(row)
            verification = (
                self.verify_receive_frontier(
                    item["frontier_id"]
                )
            )
            if not verification["ok"]:
                raise RuntimeError(
                    RECEIVE_FRONTIER_ERROR
                    + ": existing frontier readback verification failed"
                )
            item["verification"] = verification
            item["deduplicated"] = True
            return item

        frontier_id = (
            "rel-receive-frontier-" + uuid.uuid4().hex
        )
        with self.connect() as c:
            c.execute(
                """
                INSERT INTO action_receive_frontiers(
                    frontier_id,relation_id,
                    receiver_person_id,domain,
                    history_json,history_manifest_json,
                    source_tier,frontier_rung,
                    frontier_semantic_class,
                    frontier_state,status,
                    source_manifest_sha256,
                    frontier_fingerprint,note,
                    metadata_json,created_at
                ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                """,
                (
                    frontier_id,
                    relation_id,
                    receiver_person_id,
                    domain,
                    _json(normalized_history),
                    _json(history_manifest),
                    source_tier,
                    frontier_rung,
                    frontier_semantic_class,
                    frontier_state,
                    status,
                    source_hash,
                    fingerprint,
                    _clean(note, 8000),
                    _json(metadata),
                    now(),
                ),
            )
            self._audit(
                c,
                relation_id,
                "RECEIVE_FRONTIER_CLASSIFIED",
                "action_frontier",
                frontier_id,
                actor=actor,
                payload={
                    "schema": RECEIVE_FRONTIER_SCHEMA,
                    "receiver_person_id":
                        receiver_person_id,
                    "domain": domain,
                    "frontier_rung": frontier_rung,
                    "frontier_state": frontier_state,
                    "status": status,
                    "source_tier": source_tier,
                    "same_code_required": False,
                    "consent_inferred": False,
                    "probe_recommended": False,
                },
            )
            row = c.execute(
                """
                SELECT * FROM action_receive_frontiers
                WHERE frontier_id=?
                """,
                (frontier_id,),
            ).fetchone()

        item = self._receive_frontier_item(row)
        verification = self.verify_receive_frontier(
            frontier_id
        )
        if not verification["ok"]:
            raise RuntimeError(
                RECEIVE_FRONTIER_ERROR
                + ": frontier readback verification failed"
            )
        item["verification"] = verification
        item["deduplicated"] = False
        return item

    def list_receive_frontiers(
        self,
        relation_id: str,
        *,
        receiver_person_id: str | None = None,
        domain: str | None = None,
        limit: int = 200,
    ) -> list[dict[str, Any]]:
        relation_id = _clean(relation_id, 300)
        self.get_relation(relation_id)
        clauses = ["relation_id=?"]
        args: list[Any] = [relation_id]
        if receiver_person_id:
            clauses.append("receiver_person_id=?")
            args.append(_clean(receiver_person_id, 300))
        if domain:
            normalized_domain = _clean(domain, 10).upper()
            if normalized_domain not in {"R", "S"}:
                raise ValueError(
                    RECEIVE_FRONTIER_ERROR
                    + ": domain must be R or S"
                )
            clauses.append("domain=?")
            args.append(normalized_domain)
        args.append(max(1, min(1000, int(limit))))
        with self.connect() as c:
            rows = c.execute(
                f"""
                SELECT * FROM action_receive_frontiers
                WHERE {' AND '.join(clauses)}
                ORDER BY created_at DESC
                LIMIT ?
                """,
                tuple(args),
            ).fetchall()
        return [
            self._receive_frontier_item(row)
            for row in rows
        ]

    def verify_receive_frontier(
        self,
        frontier_id: str,
    ) -> dict[str, Any]:
        frontier_id = _clean(frontier_id, 300)
        with self.connect() as c:
            row = c.execute(
                """
                SELECT * FROM action_receive_frontiers
                WHERE frontier_id=?
                """,
                (frontier_id,),
            ).fetchone()
        if row is None:
            return {
                "ok": False,
                "schema": RECEIVE_FRONTIER_SCHEMA,
                "errors": ["missing_receive_frontier"],
            }
        item = self._receive_frontier_item(row)
        errors: list[str] = []
        try:
            (
                expected_history,
                expected_manifest,
                expected_receiver,
                expected_domain,
                expected_tier,
                expected_rung,
                expected_semantic_class,
                expected_state,
                expected_status,
                expected_metadata,
            ) = self._receive_frontier_projection(
                relation_id=item["relation_id"],
                action_history=item["history"],
            )
        except (KeyError, RuntimeError, ValueError) as exc:
            return {
                "ok": False,
                "schema": RECEIVE_FRONTIER_SCHEMA,
                "frontier_id": frontier_id,
                "errors": [
                    "receive_frontier_source_invalid"
                ],
                "detail": str(exc),
            }
        expected_hash = (
            self._receive_frontier_source_manifest_sha256(
                relation_id=item["relation_id"],
                receiver_person_id=expected_receiver,
                domain=expected_domain,
                history=expected_history,
                history_manifest=expected_manifest,
                frontier_rung=expected_rung,
                frontier_state=expected_state,
                status=expected_status,
            )
        )
        checks = (
            (
                item["receiver_person_id"],
                expected_receiver,
                "receive_frontier_receiver_mismatch",
            ),
            (
                item["domain"],
                expected_domain,
                "receive_frontier_domain_mismatch",
            ),
            (
                item["history"],
                expected_history,
                "receive_frontier_history_mismatch",
            ),
            (
                item["history_manifest"],
                expected_manifest,
                "receive_frontier_manifest_mismatch",
            ),
            (
                item["source_tier"],
                expected_tier,
                "receive_frontier_source_tier_mismatch",
            ),
            (
                item["frontier_rung"],
                expected_rung,
                "receive_frontier_rung_mismatch",
            ),
            (
                item["frontier_semantic_class"],
                expected_semantic_class,
                "receive_frontier_semantic_class_mismatch",
            ),
            (
                item["frontier_state"],
                expected_state,
                "receive_frontier_state_mismatch",
            ),
            (
                item["status"],
                expected_status,
                "receive_frontier_status_mismatch",
            ),
            (
                item["metadata"],
                expected_metadata,
                "receive_frontier_authority_boundary_mismatch",
            ),
            (
                item["source_manifest_sha256"],
                expected_hash,
                "receive_frontier_source_manifest_hash_mismatch",
            ),
        )
        for actual, expected, error in checks:
            if actual != expected:
                errors.append(error)

        expected_fingerprint = (
            self._receive_frontier_fingerprint(
                source_manifest_sha256=expected_hash,
                source_tier=expected_tier,
                frontier_semantic_class=
                    expected_semantic_class,
                metadata=expected_metadata,
            )
        )
        if (
            item["frontier_fingerprint"]
            != expected_fingerprint
        ):
            errors.append(
                "receive_frontier_fingerprint_mismatch"
            )

        return {
            "ok": not errors,
            "schema": RECEIVE_FRONTIER_SCHEMA,
            "owner": "ActionSensor/Frontier",
            "frontier_id": frontier_id,
            "relation_id": item["relation_id"],
            "receiver_person_id":
                item["receiver_person_id"],
            "domain": item["domain"],
            "frontier_rung": item["frontier_rung"],
            "frontier_rung_code":
                item["frontier_rung_code"],
            "frontier_state": item["frontier_state"],
            "status": item["status"],
            "errors": errors,
            "authority": {
                "same_code_reciprocity_required": False,
                "non_rejection_advances_frontier": False,
                "not_received_lowers_frontier": False,
                "frontier_is_consent": False,
                "frontier_grants_escalation_permission": False,
                "frontier_is_recommendation_to_probe": False,
                "source_evidence_mutated": False,
            },
        }

    @staticmethod
    def _expressive_frontier_item(
        row: sqlite3.Row,
    ) -> dict[str, Any]:
        item = dict(row)
        item["history"] = _decode(
            item.pop("history_json"),
            [],
        )
        item["history_manifest"] = _decode(
            item.pop("history_manifest_json"),
            [],
        )
        item["metadata"] = _decode(
            item.pop("metadata_json"),
            {},
        )
        item["frontier_rung_code"] = (
            item["domain"] + str(item["frontier_rung"])
            if item["frontier_rung"] is not None
            and item["domain"] in {"R", "S"}
            else None
        )
        item["schema"] = EXPRESSIVE_FRONTIER_SCHEMA
        item["owner"] = "ActionSensor/Frontier"
        return item

    @staticmethod
    def _expressive_frontier_history(
        history: list[dict[str, Any]],
    ) -> list[dict[str, str]]:
        if not isinstance(history, list) or not history:
            raise ValueError(
                EXPRESSIVE_FRONTIER_ERROR
                + ": actor_history must be a non-empty list"
            )
        normalized: list[dict[str, str]] = []
        seen: set[str] = set()
        for raw in history:
            if not isinstance(raw, dict):
                raise ValueError(
                    EXPRESSIVE_FRONTIER_ERROR
                    + ": each actor_history item must be an object"
                )
            allowed = {"action_assessment_id"}
            unknown = sorted(set(raw) - allowed)
            if unknown:
                raise ValueError(
                    EXPRESSIVE_FRONTIER_ERROR
                    + ": unsupported actor_history field(s): "
                    + ",".join(unknown)
                )
            assessment_id = _clean(
                raw.get("action_assessment_id"),
                300,
            )
            if not assessment_id:
                raise ValueError(
                    EXPRESSIVE_FRONTIER_ERROR
                    + ": action_assessment_id is required"
                )
            if assessment_id in seen:
                raise ValueError(
                    EXPRESSIVE_FRONTIER_ERROR
                    + ": duplicate action assessment"
                )
            seen.add(assessment_id)
            normalized.append(
                {"action_assessment_id": assessment_id}
            )
        return normalized

    def _expressive_frontier_history_item(
        self,
        *,
        relation_id: str,
        item: dict[str, str],
        ordinal: int,
    ) -> dict[str, Any]:
        assessment = self._escalation_ladder_assessment(
            relation_id=relation_id,
            assessment_id=item["action_assessment_id"],
        )
        actor_person_id = (
            _clean(assessment.get("actor_person_id"), 300)
            or None
        )
        if not actor_person_id:
            raise ValueError(
                EXPRESSIVE_FRONTIER_ERROR
                + ": governed action assessment must identify actor"
            )
        relation = self.get_relation(relation_id)
        participants = {
            str(relation["person_a_id"]),
            str(relation["person_b_id"]),
        }
        if actor_person_id not in participants:
            raise ValueError(
                EXPRESSIVE_FRONTIER_ERROR
                + ": expressive actor must be a relation participant"
            )
        return {
            "ordinal": int(ordinal),
            "action_assessment_id":
                assessment["assessment_id"],
            "event_id": assessment["event_id"],
            "actor_person_id": actor_person_id,
            "target_person_id":
                assessment.get("target_person_id"),
            "domain": assessment["domain"],
            "selected_rung":
                assessment["selected_rung"],
            "semantic_class":
                assessment["semantic_class"],
            "status": assessment["status"],
            "semantic_schema":
                assessment["semantic_schema"],
            "source_tier":
                assessment["source_tier"],
            "source_manifest_sha256":
                assessment[
                    "source_manifest_sha256"
                ],
            "assessment_fingerprint":
                assessment[
                    "assessment_fingerprint"
                ],
        }

    @staticmethod
    def _expressive_frontier_source_tier(
        manifests: list[dict[str, Any]],
    ) -> str:
        rank = {"tier1": 1, "tier2": 2, "tier3": 3}
        tiers = [
            str(item.get("source_tier") or "").lower()
            for item in manifests
        ]
        if not tiers or any(tier not in rank for tier in tiers):
            return "unknown"
        return max(tiers, key=lambda tier: rank[tier])

    def _expressive_frontier_projection(
        self,
        *,
        relation_id: str,
        actor_history: list[dict[str, Any]],
    ) -> tuple[
        list[dict[str, str]],
        list[dict[str, Any]],
        str,
        str,
        str,
        int | None,
        str | None,
        str,
        str,
        dict[str, Any],
    ]:
        relation_id = _clean(relation_id, 300)
        if not relation_id:
            raise ValueError(
                EXPRESSIVE_FRONTIER_ERROR
                + ": relation_id is required"
            )
        self.get_relation(relation_id)
        normalized_history = self._expressive_frontier_history(
            actor_history
        )
        manifests = [
            self._expressive_frontier_history_item(
                relation_id=relation_id,
                item=item,
                ordinal=index,
            )
            for index, item in enumerate(
                normalized_history,
                start=1,
            )
        ]
        actors = {
            item["actor_person_id"]
            for item in manifests
        }
        domains = {
            item["domain"]
            for item in manifests
        }
        if len(actors) != 1:
            raise ValueError(
                EXPRESSIVE_FRONTIER_ERROR
                + ": actor_history must describe one actor"
            )
        if len(domains) != 1:
            raise ValueError(
                EXPRESSIVE_FRONTIER_ERROR
                + ": actor_history must describe one R or S domain"
            )
        actor_person_id = next(iter(actors))
        domain = next(iter(domains))
        if domain not in {"R", "S"}:
            raise ValueError(
                EXPRESSIVE_FRONTIER_ERROR
                + ": actor_history domain must be R or S"
            )

        classified = [
            item
            for item in manifests
            if item["status"] == "CLASSIFIED"
            and item["selected_rung"] is not None
        ]
        frontier_rung = (
            max(int(item["selected_rung"]) for item in classified)
            if classified
            else None
        )
        frontier_semantic_class = None
        if frontier_rung is not None:
            top = next(
                item
                for item in classified
                if int(item["selected_rung"]) == frontier_rung
            )
            frontier_semantic_class = top["semantic_class"]

        unresolved = [
            item
            for item in manifests
            if item["status"] != "CLASSIFIED"
            or item["selected_rung"] is None
        ]
        if frontier_rung is not None and not unresolved:
            status = "CONFIRMED"
            frontier_state = domain + str(frontier_rung)
        elif frontier_rung is not None:
            status = "UNKNOWN_UNRESOLVED"
            frontier_state = domain + str(frontier_rung)
        elif unresolved and all(
            item["status"] == "UNKNOWN_NO_DATA"
            for item in unresolved
        ):
            status = "UNKNOWN_NO_DATA"
            frontier_state = "UNKNOWN"
        else:
            status = "UNKNOWN_UNRESOLVED"
            frontier_state = "UNKNOWN"

        source_tier = self._expressive_frontier_source_tier(
            manifests
        )
        metadata = {
            "source_capability": "CAP-131",
            "source_contract_class":
                "REPEATED-BEHAVIOR",
            "source_cluster": "C07",
            "work_type": "STATE MODEL",
            "owner": "ActionSensor/Frontier",
            "frontier_definition":
                "highest governed R or S action rung self-generated by one actor in supplied verified history",
            "receive_required": False,
            "reciprocity_required": False,
            "sustain_required": False,
            "initiation_required": False,
            "reinitiation_required": False,
            "escalation_required": False,
            "receive_frontier_mutated": False,
            "expressive_frontier_is_receive_frontier":
                False,
            "expressive_frontier_is_agency_progression":
                False,
            "rung_height_infers_initiation": False,
            "rung_height_infers_agency": False,
            "unknown_history_erases_confirmed_lower_bound":
                False,
            "frontier_rung_is_confirmed_lower_bound":
                bool(
                    frontier_rung is not None
                    and status == "UNKNOWN_UNRESOLVED"
                ),
            "history_order_preserved": True,
            "classifier_reorders_history": False,
            "frontier_is_consent": False,
            "frontier_is_formal_selection": False,
            "frontier_grants_escalation_permission": False,
            "frontier_is_recommendation_to_probe": False,
            "threshold_calibration_performed": False,
            "source_evidence_mutated": False,
            "wall_state_mutated": False,
            "relationship_state_mutated": False,
            "live_lane_mutated": False,
            "historical_lane_mutated": False,
        }
        return (
            normalized_history,
            manifests,
            actor_person_id,
            domain,
            source_tier,
            frontier_rung,
            frontier_semantic_class,
            frontier_state,
            status,
            metadata,
        )

    @staticmethod
    def _expressive_frontier_source_manifest_sha256(
        *,
        relation_id: str,
        actor_person_id: str,
        domain: str,
        history: list[dict[str, str]],
        history_manifest: list[dict[str, Any]],
        frontier_rung: int | None,
        frontier_state: str,
        status: str,
    ) -> str:
        return hashlib.sha256(
            _json(
                {
                    "relation_id": relation_id,
                    "actor_person_id": actor_person_id,
                    "domain": domain,
                    "history": history,
                    "history_manifest":
                        history_manifest,
                    "frontier_rung": frontier_rung,
                    "frontier_state": frontier_state,
                    "status": status,
                }
            ).encode("utf-8")
        ).hexdigest()

    @staticmethod
    def _expressive_frontier_fingerprint(
        *,
        source_manifest_sha256: str,
        source_tier: str,
        frontier_semantic_class: str | None,
        metadata: dict[str, Any],
    ) -> str:
        return hashlib.sha256(
            _json(
                {
                    "source_manifest_sha256":
                        source_manifest_sha256,
                    "source_tier": source_tier,
                    "frontier_semantic_class":
                        frontier_semantic_class,
                    "metadata": metadata,
                }
            ).encode("utf-8")
        ).hexdigest()

    def classify_expressive_frontier(
        self,
        *,
        relation_id: str,
        actor_history: list[dict[str, Any]],
        note: str = "",
        actor: str = "system",
    ) -> dict[str, Any]:
        relation_id = _clean(relation_id, 300)
        (
            normalized_history,
            history_manifest,
            actor_person_id,
            domain,
            source_tier,
            frontier_rung,
            frontier_semantic_class,
            frontier_state,
            status,
            metadata,
        ) = self._expressive_frontier_projection(
            relation_id=relation_id,
            actor_history=actor_history,
        )
        source_hash = (
            self._expressive_frontier_source_manifest_sha256(
                relation_id=relation_id,
                actor_person_id=actor_person_id,
                domain=domain,
                history=normalized_history,
                history_manifest=history_manifest,
                frontier_rung=frontier_rung,
                frontier_state=frontier_state,
                status=status,
            )
        )
        fingerprint = (
            self._expressive_frontier_fingerprint(
                source_manifest_sha256=source_hash,
                source_tier=source_tier,
                frontier_semantic_class=
                    frontier_semantic_class,
                metadata=metadata,
            )
        )

        with self.connect() as c:
            rows = c.execute(
                """
                SELECT * FROM action_expressive_frontiers
                WHERE frontier_fingerprint=?
                ORDER BY created_at ASC
                """,
                (fingerprint,),
            ).fetchall()
        for row in rows:
            item = self._expressive_frontier_item(row)
            verification = (
                self.verify_expressive_frontier(
                    item["frontier_id"]
                )
            )
            if not verification["ok"]:
                raise RuntimeError(
                    EXPRESSIVE_FRONTIER_ERROR
                    + ": existing frontier readback verification failed"
                )
            item["verification"] = verification
            item["deduplicated"] = True
            return item

        frontier_id = (
            "rel-expressive-frontier-" + uuid.uuid4().hex
        )
        with self.connect() as c:
            c.execute(
                """
                INSERT INTO action_expressive_frontiers(
                    frontier_id,relation_id,
                    actor_person_id,domain,
                    history_json,history_manifest_json,
                    source_tier,frontier_rung,
                    frontier_semantic_class,
                    frontier_state,status,
                    source_manifest_sha256,
                    frontier_fingerprint,note,
                    metadata_json,created_at
                ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                """,
                (
                    frontier_id,
                    relation_id,
                    actor_person_id,
                    domain,
                    _json(normalized_history),
                    _json(history_manifest),
                    source_tier,
                    frontier_rung,
                    frontier_semantic_class,
                    frontier_state,
                    status,
                    source_hash,
                    fingerprint,
                    _clean(note, 8000),
                    _json(metadata),
                    now(),
                ),
            )
            self._audit(
                c,
                relation_id,
                "EXPRESSIVE_FRONTIER_CLASSIFIED",
                "action_frontier",
                frontier_id,
                actor=actor,
                payload={
                    "schema": EXPRESSIVE_FRONTIER_SCHEMA,
                    "actor_person_id": actor_person_id,
                    "domain": domain,
                    "frontier_rung": frontier_rung,
                    "frontier_state": frontier_state,
                    "status": status,
                    "source_tier": source_tier,
                    "receive_required": False,
                    "agency_inferred": False,
                    "consent_inferred": False,
                    "probe_recommended": False,
                },
            )
            row = c.execute(
                """
                SELECT * FROM action_expressive_frontiers
                WHERE frontier_id=?
                """,
                (frontier_id,),
            ).fetchone()

        item = self._expressive_frontier_item(row)
        verification = self.verify_expressive_frontier(
            frontier_id
        )
        if not verification["ok"]:
            raise RuntimeError(
                EXPRESSIVE_FRONTIER_ERROR
                + ": frontier readback verification failed"
            )
        item["verification"] = verification
        item["deduplicated"] = False
        return item

    def list_expressive_frontiers(
        self,
        relation_id: str,
        *,
        actor_person_id: str | None = None,
        domain: str | None = None,
        limit: int = 200,
    ) -> list[dict[str, Any]]:
        relation_id = _clean(relation_id, 300)
        self.get_relation(relation_id)
        clauses = ["relation_id=?"]
        args: list[Any] = [relation_id]
        if actor_person_id:
            clauses.append("actor_person_id=?")
            args.append(_clean(actor_person_id, 300))
        if domain:
            normalized_domain = _clean(domain, 10).upper()
            if normalized_domain not in {"R", "S"}:
                raise ValueError(
                    EXPRESSIVE_FRONTIER_ERROR
                    + ": domain must be R or S"
                )
            clauses.append("domain=?")
            args.append(normalized_domain)
        args.append(max(1, min(1000, int(limit))))
        with self.connect() as c:
            rows = c.execute(
                f"""
                SELECT * FROM action_expressive_frontiers
                WHERE {' AND '.join(clauses)}
                ORDER BY created_at DESC
                LIMIT ?
                """,
                tuple(args),
            ).fetchall()
        return [
            self._expressive_frontier_item(row)
            for row in rows
        ]

    def verify_expressive_frontier(
        self,
        frontier_id: str,
    ) -> dict[str, Any]:
        frontier_id = _clean(frontier_id, 300)
        with self.connect() as c:
            row = c.execute(
                """
                SELECT * FROM action_expressive_frontiers
                WHERE frontier_id=?
                """,
                (frontier_id,),
            ).fetchone()
        if row is None:
            return {
                "ok": False,
                "schema": EXPRESSIVE_FRONTIER_SCHEMA,
                "errors": ["missing_expressive_frontier"],
            }
        item = self._expressive_frontier_item(row)
        errors: list[str] = []
        try:
            (
                expected_history,
                expected_manifest,
                expected_actor,
                expected_domain,
                expected_tier,
                expected_rung,
                expected_semantic_class,
                expected_state,
                expected_status,
                expected_metadata,
            ) = self._expressive_frontier_projection(
                relation_id=item["relation_id"],
                actor_history=item["history"],
            )
        except (KeyError, RuntimeError, ValueError) as exc:
            return {
                "ok": False,
                "schema": EXPRESSIVE_FRONTIER_SCHEMA,
                "frontier_id": frontier_id,
                "errors": [
                    "expressive_frontier_source_invalid"
                ],
                "detail": str(exc),
            }
        expected_hash = (
            self._expressive_frontier_source_manifest_sha256(
                relation_id=item["relation_id"],
                actor_person_id=expected_actor,
                domain=expected_domain,
                history=expected_history,
                history_manifest=expected_manifest,
                frontier_rung=expected_rung,
                frontier_state=expected_state,
                status=expected_status,
            )
        )
        checks = (
            (
                item["actor_person_id"],
                expected_actor,
                "expressive_frontier_actor_mismatch",
            ),
            (
                item["domain"],
                expected_domain,
                "expressive_frontier_domain_mismatch",
            ),
            (
                item["history"],
                expected_history,
                "expressive_frontier_history_mismatch",
            ),
            (
                item["history_manifest"],
                expected_manifest,
                "expressive_frontier_manifest_mismatch",
            ),
            (
                item["source_tier"],
                expected_tier,
                "expressive_frontier_source_tier_mismatch",
            ),
            (
                item["frontier_rung"],
                expected_rung,
                "expressive_frontier_rung_mismatch",
            ),
            (
                item["frontier_semantic_class"],
                expected_semantic_class,
                "expressive_frontier_semantic_class_mismatch",
            ),
            (
                item["frontier_state"],
                expected_state,
                "expressive_frontier_state_mismatch",
            ),
            (
                item["status"],
                expected_status,
                "expressive_frontier_status_mismatch",
            ),
            (
                item["metadata"],
                expected_metadata,
                "expressive_frontier_authority_boundary_mismatch",
            ),
            (
                item["source_manifest_sha256"],
                expected_hash,
                "expressive_frontier_source_manifest_hash_mismatch",
            ),
        )
        for actual, expected, error in checks:
            if actual != expected:
                errors.append(error)

        expected_fingerprint = (
            self._expressive_frontier_fingerprint(
                source_manifest_sha256=expected_hash,
                source_tier=expected_tier,
                frontier_semantic_class=
                    expected_semantic_class,
                metadata=expected_metadata,
            )
        )
        if (
            item["frontier_fingerprint"]
            != expected_fingerprint
        ):
            errors.append(
                "expressive_frontier_fingerprint_mismatch"
            )

        return {
            "ok": not errors,
            "schema": EXPRESSIVE_FRONTIER_SCHEMA,
            "owner": "ActionSensor/Frontier",
            "frontier_id": frontier_id,
            "relation_id": item["relation_id"],
            "actor_person_id":
                item["actor_person_id"],
            "domain": item["domain"],
            "frontier_rung": item["frontier_rung"],
            "frontier_rung_code":
                item["frontier_rung_code"],
            "frontier_state": item["frontier_state"],
            "status": item["status"],
            "errors": errors,
            "authority": {
                "receive_required": False,
                "reciprocity_required": False,
                "rung_height_infers_agency": False,
                "frontier_is_consent": False,
                "frontier_grants_escalation_permission": False,
                "frontier_is_recommendation_to_probe": False,
                "source_evidence_mutated": False,
            },
        }

    @staticmethod
    def _horizontal_agency_item(
        row: sqlite3.Row,
    ) -> dict[str, Any]:
        item = dict(row)
        item["episode_history"] = _decode(
            item.pop("episode_history_json"),
            [],
        )
        item["episode_manifest"] = _decode(
            item.pop("episode_manifest_json"),
            [],
        )
        item["agency_roles"] = _decode(
            item.pop("agency_roles_json"),
            [],
        )
        item["metadata"] = _decode(
            item.pop("metadata_json"),
            {},
        )
        item["schema"] = HORIZONTAL_AGENCY_SCHEMA
        item["owner"] = "ActionSensor/AgencyModel"
        return item

    @staticmethod
    def _horizontal_agency_history(
        history: list[dict[str, Any]],
    ) -> list[dict[str, Any]]:
        if not isinstance(history, list) or not history:
            raise ValueError(
                HORIZONTAL_AGENCY_ERROR
                + ": episode_history must be a non-empty list"
            )
        allowed_roles = {
            "branch_originator",
            "rung_introducer",
            "rung_returner",
            "lane_driver",
            "initiator",
            "sustainer",
            "returner",
            "reinitiator",
            "escalator",
        }
        normalized: list[dict[str, Any]] = []
        seen_episodes: set[str] = set()
        seen_events: set[str] = set()
        for raw in history:
            if not isinstance(raw, dict):
                raise ValueError(
                    HORIZONTAL_AGENCY_ERROR
                    + ": each episode_history item must be an object"
                )
            allowed = {
                "episode_id",
                "event_ids",
                "actor_person_id",
                "agency_roles",
                "independent_autonomous",
                "insufficient_agency_evidence",
                "source_basis",
            }
            unknown = sorted(set(raw) - allowed)
            if unknown:
                raise ValueError(
                    HORIZONTAL_AGENCY_ERROR
                    + ": unsupported episode_history field(s): "
                    + ",".join(unknown)
                )
            episode_id = _clean(
                raw.get("episode_id"),
                500,
            )
            actor_person_id = _clean(
                raw.get("actor_person_id"),
                300,
            )
            event_ids_raw = raw.get("event_ids")
            roles_raw = raw.get("agency_roles")
            if (
                not episode_id
                or not actor_person_id
                or not isinstance(event_ids_raw, list)
                or not event_ids_raw
                or not isinstance(roles_raw, list)
            ):
                raise ValueError(
                    HORIZONTAL_AGENCY_ERROR
                    + ": episode_id, actor_person_id, event_ids, and agency_roles are required"
                )
            if episode_id in seen_episodes:
                raise ValueError(
                    HORIZONTAL_AGENCY_ERROR
                    + ": duplicate episode_id"
                )
            seen_episodes.add(episode_id)

            event_ids = [
                _clean(value, 300)
                for value in event_ids_raw
            ]
            if any(not value for value in event_ids):
                raise ValueError(
                    HORIZONTAL_AGENCY_ERROR
                    + ": event_ids must be non-empty strings"
                )
            if len(set(event_ids)) != len(event_ids):
                raise ValueError(
                    HORIZONTAL_AGENCY_ERROR
                    + ": one agency episode cannot repeat an event"
                )
            overlap = seen_events.intersection(event_ids)
            if overlap:
                raise ValueError(
                    HORIZONTAL_AGENCY_ERROR
                    + ": agency episodes cannot share events"
                )
            seen_events.update(event_ids)

            roles: list[str] = []
            for role in roles_raw:
                cleaned_role = _clean(role, 80).lower()
                if cleaned_role not in allowed_roles:
                    raise ValueError(
                        HORIZONTAL_AGENCY_ERROR
                        + ": unsupported agency role "
                        + cleaned_role
                    )
                if cleaned_role not in roles:
                    roles.append(cleaned_role)

            independent = raw.get("independent_autonomous")
            if (
                independent is not None
                and not isinstance(independent, bool)
            ):
                raise ValueError(
                    HORIZONTAL_AGENCY_ERROR
                    + ": independent_autonomous must be boolean"
                )
            insufficient = raw.get(
                "insufficient_agency_evidence",
                False,
            )
            if not isinstance(insufficient, bool):
                raise ValueError(
                    HORIZONTAL_AGENCY_ERROR
                    + ": insufficient_agency_evidence must be boolean"
                )
            if independent is True and not roles:
                raise ValueError(
                    HORIZONTAL_AGENCY_ERROR
                    + ": independent agency credit requires at least one role"
                )
            basis = _clean(
                raw.get("source_basis"),
                2000,
            )
            normalized.append(
                {
                    "episode_id": episode_id,
                    "event_ids": event_ids,
                    "actor_person_id": actor_person_id,
                    "agency_roles": roles,
                    "independent_autonomous":
                        independent,
                    "insufficient_agency_evidence":
                        insufficient,
                    "source_basis": basis or None,
                }
            )
        return normalized

    def _horizontal_agency_episode_manifest(
        self,
        *,
        relation_id: str,
        episode: dict[str, Any],
        ordinal: int,
    ) -> dict[str, Any]:
        relation = self.get_relation(relation_id)
        participants = {
            str(relation["person_a_id"]),
            str(relation["person_b_id"]),
        }
        actor_person_id = episode["actor_person_id"]
        if actor_person_id not in participants:
            raise ValueError(
                HORIZONTAL_AGENCY_ERROR
                + ": agency actor must be a relation participant"
            )

        events: list[dict[str, Any]] = []
        with self.connect() as c:
            for event_ordinal, event_id in enumerate(
                episode["event_ids"],
                start=1,
            ):
                row = c.execute(
                    """
                    SELECT * FROM evidence_events
                    WHERE relation_id=? AND event_id=?
                    """,
                    (relation_id, event_id),
                ).fetchone()
                if row is None:
                    raise KeyError(event_id)
                event = self._event(row)
                bound_episode_id = _clean(
                    event.get("episode_id"),
                    500,
                )
                if (
                    bound_episode_id
                    and bound_episode_id
                    != episode["episode_id"]
                ):
                    raise ValueError(
                        HORIZONTAL_AGENCY_ERROR
                        + ": event episode_id conflicts with agency episode"
                    )
                events.append(
                    {
                        **self._reinitiation_event_manifest(
                            event,
                            ordinal=event_ordinal,
                        ),
                        "episode_id":
                            bound_episode_id or None,
                    }
                )

        actor_events = [
            event
            for event in events
            if _clean(
                event.get("actor_person_id"),
                300,
            ) == actor_person_id
        ]
        if not actor_events:
            raise ValueError(
                HORIZONTAL_AGENCY_ERROR
                + ": agency actor must author at least one episode event"
            )
        event_days = sorted(
            {
                str(event["event_time"])[:10]
                for event in actor_events
                if event.get("event_time")
            }
        )
        if not event_days:
            raise ValueError(
                HORIZONTAL_AGENCY_ERROR
                + ": agency episode requires dated actor evidence"
            )

        return {
            "ordinal": int(ordinal),
            "episode_id": episode["episode_id"],
            "actor_person_id": actor_person_id,
            "event_ids": list(episode["event_ids"]),
            "events": events,
            "actor_event_days": event_days,
            "agency_roles":
                list(episode["agency_roles"]),
            "independent_autonomous":
                episode["independent_autonomous"],
            "insufficient_agency_evidence":
                bool(
                    episode[
                        "insufficient_agency_evidence"
                    ]
                ),
            "source_basis":
                episode["source_basis"],
        }

    @staticmethod
    def _horizontal_agency_source_tier(
        manifests: list[dict[str, Any]],
    ) -> str:
        rank = {"tier1": 1, "tier2": 2, "tier3": 3}
        tiers: list[str] = []
        for episode in manifests:
            for event in episode.get("events", []):
                tier = str(
                    event.get("source_tier") or ""
                ).lower()
                if tier:
                    tiers.append(tier)
        if not tiers or any(tier not in rank for tier in tiers):
            return "unknown"
        return max(tiers, key=lambda tier: rank[tier])

    def _horizontal_agency_projection(
        self,
        *,
        relation_id: str,
        episode_history: list[dict[str, Any]],
    ) -> tuple[
        list[dict[str, Any]],
        list[dict[str, Any]],
        str,
        str,
        int,
        int,
        list[str],
        str,
        str,
        dict[str, Any],
    ]:
        relation_id = _clean(relation_id, 300)
        if not relation_id:
            raise ValueError(
                HORIZONTAL_AGENCY_ERROR
                + ": relation_id is required"
            )
        self.get_relation(relation_id)
        normalized = self._horizontal_agency_history(
            episode_history
        )
        manifests = [
            self._horizontal_agency_episode_manifest(
                relation_id=relation_id,
                episode=episode,
                ordinal=index,
            )
            for index, episode in enumerate(
                normalized,
                start=1,
            )
        ]
        actors = {
            episode["actor_person_id"]
            for episode in manifests
        }
        if len(actors) != 1:
            raise ValueError(
                HORIZONTAL_AGENCY_ERROR
                + ": episode_history must describe one actor"
            )
        actor_person_id = next(iter(actors))

        credited = [
            episode
            for episode in manifests
            if (
                episode["independent_autonomous"] is True
                and episode["agency_roles"]
                and not episode[
                    "insufficient_agency_evidence"
                ]
            )
        ]
        unresolved = [
            episode
            for episode in manifests
            if (
                episode[
                    "insufficient_agency_evidence"
                ]
                or episode[
                    "independent_autonomous"
                ] is None
            )
        ]
        independent_episode_count = len(credited)
        credited_days = sorted(
            {
                day
                for episode in credited
                for day in episode["actor_event_days"]
            }
        )
        distinct_day_count = len(credited_days)
        role_set = sorted(
            {
                role
                for episode in credited
                for role in episode["agency_roles"]
            }
        )

        if (
            independent_episode_count >= 2
            and distinct_day_count >= 2
        ):
            progression_state = (
                "CROSS_DAY_HORIZONTAL_AGENCY_ESTABLISHED"
            )
            status = (
                "UNKNOWN_UNRESOLVED"
                if unresolved
                else "CLASSIFIED"
            )
        elif independent_episode_count >= 1:
            progression_state = (
                "HORIZONTAL_AGENCY_OBSERVED"
            )
            status = (
                "UNKNOWN_UNRESOLVED"
                if unresolved
                else "CLASSIFIED"
            )
        elif unresolved:
            progression_state = "UNKNOWN"
            status = "UNKNOWN_UNRESOLVED"
        else:
            progression_state = (
                "NO_HORIZONTAL_AGENCY_ESTABLISHED"
            )
            status = "CLASSIFIED"

        source_tier = self._horizontal_agency_source_tier(
            manifests
        )
        metadata = {
            "source_capability": "CAP-132",
            "source_contract_class":
                "REPEATED-BEHAVIOR",
            "source_cluster": "C07",
            "work_type": "STATE MODEL",
            "owner": "ActionSensor/AgencyModel",
            "progression_definition":
                "actor-specific independent/autonomous agency recurrence across governed episodes and days",
            "cross_day_requires_two_independent_episodes":
                True,
            "cross_day_requires_two_distinct_days":
                True,
            "agency_roles_are_ordinal": False,
            "role_diversity_required_for_progression":
                False,
            "expressive_rung_required": False,
            "expressive_rung_height_used": False,
            "higher_intensity_is_stronger_agency":
                False,
            "horizontal_agency_can_precede_vertical_intensity":
                True,
            "initiator_rewrites_from_later_agency":
                False,
            "receive_required": False,
            "reciprocity_required": False,
            "sustain_required": False,
            "formal_selection_inferred": False,
            "behavioral_selection_written": False,
            "consent_inferred": False,
            "escalation_permission_inferred": False,
            "recommendation_to_probe": False,
            "source_evidence_mutated": False,
            "expressive_frontier_mutated": False,
            "receive_frontier_mutated": False,
            "wall_state_mutated": False,
            "relationship_state_mutated": False,
            "live_lane_mutated": False,
            "historical_lane_mutated": False,
        }
        return (
            normalized,
            manifests,
            actor_person_id,
            source_tier,
            independent_episode_count,
            distinct_day_count,
            role_set,
            progression_state,
            status,
            metadata,
        )

    @staticmethod
    def _horizontal_agency_source_manifest_sha256(
        *,
        relation_id: str,
        actor_person_id: str,
        episode_history: list[dict[str, Any]],
        episode_manifest: list[dict[str, Any]],
        independent_episode_count: int,
        distinct_day_count: int,
        agency_roles: list[str],
        progression_state: str,
        status: str,
    ) -> str:
        return hashlib.sha256(
            _json(
                {
                    "relation_id": relation_id,
                    "actor_person_id":
                        actor_person_id,
                    "episode_history":
                        episode_history,
                    "episode_manifest":
                        episode_manifest,
                    "independent_episode_count":
                        independent_episode_count,
                    "distinct_day_count":
                        distinct_day_count,
                    "agency_roles": agency_roles,
                    "progression_state":
                        progression_state,
                    "status": status,
                }
            ).encode("utf-8")
        ).hexdigest()

    @staticmethod
    def _horizontal_agency_fingerprint(
        *,
        source_manifest_sha256: str,
        source_tier: str,
        metadata: dict[str, Any],
    ) -> str:
        return hashlib.sha256(
            _json(
                {
                    "source_manifest_sha256":
                        source_manifest_sha256,
                    "source_tier": source_tier,
                    "metadata": metadata,
                }
            ).encode("utf-8")
        ).hexdigest()

    def classify_horizontal_agency_progression(
        self,
        *,
        relation_id: str,
        episode_history: list[dict[str, Any]],
        note: str = "",
        actor: str = "system",
    ) -> dict[str, Any]:
        relation_id = _clean(relation_id, 300)
        (
            normalized,
            manifests,
            actor_person_id,
            source_tier,
            independent_episode_count,
            distinct_day_count,
            role_set,
            progression_state,
            status,
            metadata,
        ) = self._horizontal_agency_projection(
            relation_id=relation_id,
            episode_history=episode_history,
        )
        source_hash = (
            self._horizontal_agency_source_manifest_sha256(
                relation_id=relation_id,
                actor_person_id=actor_person_id,
                episode_history=normalized,
                episode_manifest=manifests,
                independent_episode_count=
                    independent_episode_count,
                distinct_day_count=distinct_day_count,
                agency_roles=role_set,
                progression_state=progression_state,
                status=status,
            )
        )
        fingerprint = self._horizontal_agency_fingerprint(
            source_manifest_sha256=source_hash,
            source_tier=source_tier,
            metadata=metadata,
        )

        with self.connect() as c:
            rows = c.execute(
                """
                SELECT *
                FROM action_horizontal_agency_progressions
                WHERE progression_fingerprint=?
                ORDER BY created_at ASC
                """,
                (fingerprint,),
            ).fetchall()
        for row in rows:
            item = self._horizontal_agency_item(row)
            verification = (
                self.verify_horizontal_agency_progression(
                    item["progression_id"]
                )
            )
            if not verification["ok"]:
                raise RuntimeError(
                    HORIZONTAL_AGENCY_ERROR
                    + ": existing progression readback verification failed"
                )
            item["verification"] = verification
            item["deduplicated"] = True
            return item

        progression_id = (
            "rel-horizontal-agency-"
            + uuid.uuid4().hex
        )
        with self.connect() as c:
            c.execute(
                """
                INSERT INTO action_horizontal_agency_progressions(
                    progression_id,relation_id,
                    actor_person_id,episode_history_json,
                    episode_manifest_json,source_tier,
                    independent_episode_count,
                    distinct_day_count,agency_roles_json,
                    progression_state,status,
                    source_manifest_sha256,
                    progression_fingerprint,note,
                    metadata_json,created_at
                ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                """,
                (
                    progression_id,
                    relation_id,
                    actor_person_id,
                    _json(normalized),
                    _json(manifests),
                    source_tier,
                    independent_episode_count,
                    distinct_day_count,
                    _json(role_set),
                    progression_state,
                    status,
                    source_hash,
                    fingerprint,
                    _clean(note, 8000),
                    _json(metadata),
                    now(),
                ),
            )
            self._audit(
                c,
                relation_id,
                "HORIZONTAL_AGENCY_CLASSIFIED",
                "action_agency",
                progression_id,
                actor=actor,
                payload={
                    "schema": HORIZONTAL_AGENCY_SCHEMA,
                    "actor_person_id":
                        actor_person_id,
                    "independent_episode_count":
                        independent_episode_count,
                    "distinct_day_count":
                        distinct_day_count,
                    "agency_roles": role_set,
                    "progression_state":
                        progression_state,
                    "status": status,
                    "expressive_rung_used": False,
                    "formal_selection_inferred": False,
                    "consent_inferred": False,
                },
            )
            row = c.execute(
                """
                SELECT *
                FROM action_horizontal_agency_progressions
                WHERE progression_id=?
                """,
                (progression_id,),
            ).fetchone()

        item = self._horizontal_agency_item(row)
        verification = (
            self.verify_horizontal_agency_progression(
                progression_id
            )
        )
        if not verification["ok"]:
            raise RuntimeError(
                HORIZONTAL_AGENCY_ERROR
                + ": progression readback verification failed"
            )
        item["verification"] = verification
        item["deduplicated"] = False
        return item

    def list_horizontal_agency_progressions(
        self,
        relation_id: str,
        *,
        actor_person_id: str | None = None,
        limit: int = 200,
    ) -> list[dict[str, Any]]:
        relation_id = _clean(relation_id, 300)
        self.get_relation(relation_id)
        clauses = ["relation_id=?"]
        args: list[Any] = [relation_id]
        if actor_person_id:
            clauses.append("actor_person_id=?")
            args.append(_clean(actor_person_id, 300))
        args.append(max(1, min(1000, int(limit))))
        with self.connect() as c:
            rows = c.execute(
                f"""
                SELECT *
                FROM action_horizontal_agency_progressions
                WHERE {' AND '.join(clauses)}
                ORDER BY created_at DESC
                LIMIT ?
                """,
                tuple(args),
            ).fetchall()
        return [
            self._horizontal_agency_item(row)
            for row in rows
        ]

    def verify_horizontal_agency_progression(
        self,
        progression_id: str,
    ) -> dict[str, Any]:
        progression_id = _clean(progression_id, 300)
        with self.connect() as c:
            row = c.execute(
                """
                SELECT *
                FROM action_horizontal_agency_progressions
                WHERE progression_id=?
                """,
                (progression_id,),
            ).fetchone()
        if row is None:
            return {
                "ok": False,
                "schema": HORIZONTAL_AGENCY_SCHEMA,
                "errors": [
                    "missing_horizontal_agency_progression"
                ],
            }
        item = self._horizontal_agency_item(row)
        errors: list[str] = []
        try:
            (
                expected_history,
                expected_manifest,
                expected_actor,
                expected_tier,
                expected_episode_count,
                expected_day_count,
                expected_roles,
                expected_state,
                expected_status,
                expected_metadata,
            ) = self._horizontal_agency_projection(
                relation_id=item["relation_id"],
                episode_history=item["episode_history"],
            )
        except (KeyError, RuntimeError, ValueError) as exc:
            return {
                "ok": False,
                "schema": HORIZONTAL_AGENCY_SCHEMA,
                "progression_id": progression_id,
                "errors": [
                    "horizontal_agency_source_invalid"
                ],
                "detail": str(exc),
            }
        expected_hash = (
            self._horizontal_agency_source_manifest_sha256(
                relation_id=item["relation_id"],
                actor_person_id=expected_actor,
                episode_history=expected_history,
                episode_manifest=expected_manifest,
                independent_episode_count=
                    expected_episode_count,
                distinct_day_count=expected_day_count,
                agency_roles=expected_roles,
                progression_state=expected_state,
                status=expected_status,
            )
        )
        checks = (
            (
                item["actor_person_id"],
                expected_actor,
                "horizontal_agency_actor_mismatch",
            ),
            (
                item["episode_history"],
                expected_history,
                "horizontal_agency_history_mismatch",
            ),
            (
                item["episode_manifest"],
                expected_manifest,
                "horizontal_agency_manifest_mismatch",
            ),
            (
                item["source_tier"],
                expected_tier,
                "horizontal_agency_source_tier_mismatch",
            ),
            (
                item["independent_episode_count"],
                expected_episode_count,
                "horizontal_agency_episode_count_mismatch",
            ),
            (
                item["distinct_day_count"],
                expected_day_count,
                "horizontal_agency_day_count_mismatch",
            ),
            (
                item["agency_roles"],
                expected_roles,
                "horizontal_agency_roles_mismatch",
            ),
            (
                item["progression_state"],
                expected_state,
                "horizontal_agency_state_mismatch",
            ),
            (
                item["status"],
                expected_status,
                "horizontal_agency_status_mismatch",
            ),
            (
                item["metadata"],
                expected_metadata,
                "horizontal_agency_authority_boundary_mismatch",
            ),
            (
                item["source_manifest_sha256"],
                expected_hash,
                "horizontal_agency_source_manifest_hash_mismatch",
            ),
        )
        for actual, expected, error in checks:
            if actual != expected:
                errors.append(error)

        expected_fingerprint = (
            self._horizontal_agency_fingerprint(
                source_manifest_sha256=expected_hash,
                source_tier=expected_tier,
                metadata=expected_metadata,
            )
        )
        if (
            item["progression_fingerprint"]
            != expected_fingerprint
        ):
            errors.append(
                "horizontal_agency_fingerprint_mismatch"
            )

        return {
            "ok": not errors,
            "schema": HORIZONTAL_AGENCY_SCHEMA,
            "owner": "ActionSensor/AgencyModel",
            "progression_id": progression_id,
            "relation_id": item["relation_id"],
            "actor_person_id":
                item["actor_person_id"],
            "independent_episode_count":
                item["independent_episode_count"],
            "distinct_day_count":
                item["distinct_day_count"],
            "agency_roles": item["agency_roles"],
            "progression_state":
                item["progression_state"],
            "status": item["status"],
            "errors": errors,
            "authority": {
                "expressive_rung_height_used": False,
                "agency_roles_are_ordinal": False,
                "formal_selection_inferred": False,
                "consent_inferred": False,
                "escalation_permission_inferred": False,
                "source_evidence_mutated": False,
            },
        }

    @staticmethod
    def _branch_steer_item(
        row: sqlite3.Row,
    ) -> dict[str, Any]:
        item = dict(row)
        item["source_manifest"] = _decode(
            item.pop("source_manifest_json"),
            {},
        )
        item["metadata"] = _decode(
            item.pop("metadata_json"),
            {},
        )
        item["probe_rung_code"] = (
            item["domain"] + str(item["probe_rung"])
            if item["domain"] in {"R", "S"}
            and item["probe_rung"] is not None
            else None
        )
        item["return_rung_code"] = (
            item["domain"] + str(item["return_rung"])
            if item["domain"] in {"R", "S"}
            and item["return_rung"] is not None
            else None
        )
        item["schema"] = BRANCH_STEER_SCHEMA
        item["owner"] = "ActionSensor/SteerClassifier"
        return item

    def _branch_steer_receive_source(
        self,
        *,
        relation_id: str,
        distinction_id: str,
    ) -> dict[str, Any]:
        distinction_id = _clean(distinction_id, 300)
        if not distinction_id:
            raise ValueError(
                BRANCH_STEER_ERROR
                + ": receive_distinction_id is required"
            )
        with self.connect() as c:
            row = c.execute(
                """
                SELECT *
                FROM action_receive_reciprocity_distinctions
                WHERE relation_id=? AND distinction_id=?
                """,
                (relation_id, distinction_id),
            ).fetchone()
        if row is None:
            raise KeyError(distinction_id)
        item = self._receive_reciprocity_item(row)
        verification = (
            self.verify_receive_reciprocity_distinction(
                distinction_id
            )
        )
        if not verification["ok"]:
            raise RuntimeError(
                BRANCH_STEER_ERROR
                + ": receive distinction readback verification failed"
            )
        return item

    @staticmethod
    def _branch_steer_source_tier(
        sources: list[dict[str, Any]],
    ) -> str:
        rank = {"tier1": 1, "tier2": 2, "tier3": 3}
        tiers = [
            str(item.get("source_tier") or "").lower()
            for item in sources
        ]
        if not tiers or any(tier not in rank for tier in tiers):
            return "unknown"
        return max(tiers, key=lambda tier: rank[tier])

    def _branch_steer_projection(
        self,
        *,
        relation_id: str,
        receive_distinction_id: str,
        probe_assessment_id: str,
        response_assessment_id: str,
    ) -> tuple[
        dict[str, Any],
        dict[str, Any],
        dict[str, Any],
        str | None,
        str,
        int | None,
        int | None,
        int | None,
        str,
        str,
        dict[str, Any],
        dict[str, Any],
    ]:
        relation_id = _clean(relation_id, 300)
        if not relation_id:
            raise ValueError(
                BRANCH_STEER_ERROR
                + ": relation_id is required"
            )
        self.get_relation(relation_id)
        distinction = self._branch_steer_receive_source(
            relation_id=relation_id,
            distinction_id=receive_distinction_id,
        )
        probe = self._escalation_ladder_assessment(
            relation_id=relation_id,
            assessment_id=_clean(
                probe_assessment_id,
                300,
            ),
        )
        response = self._escalation_ladder_assessment(
            relation_id=relation_id,
            assessment_id=_clean(
                response_assessment_id,
                300,
            ),
        )
        if (
            probe["assessment_id"]
            == response["assessment_id"]
        ):
            raise ValueError(
                BRANCH_STEER_ERROR
                + ": probe and response assessments must differ"
            )
        if (
            probe["event_id"]
            != distinction["probe_event_id"]
        ):
            raise ValueError(
                BRANCH_STEER_ERROR
                + ": probe assessment must classify distinction probe event"
            )
        if not distinction["response_event_id"]:
            raise ValueError(
                BRANCH_STEER_ERROR
                + ": branch steer classification requires response event"
            )
        if (
            response["event_id"]
            != distinction["response_event_id"]
        ):
            raise ValueError(
                BRANCH_STEER_ERROR
                + ": response assessment must classify distinction response event"
            )
        if (
            response.get("actor_person_id")
            != distinction["source_manifest"]
                .get("reciprocity", {})
                .get("response_actor_person_id")
        ):
            raise ValueError(
                BRANCH_STEER_ERROR
                + ": response actor must match receive distinction"
            )

        probe_domain = probe["domain"]
        response_domain = response["domain"]
        domain = (
            probe_domain
            if probe_domain == response_domain
            else None
        )
        probe_rung = probe["selected_rung"]
        return_rung = response["selected_rung"]
        receive_semantics = distinction["receive_semantics"]
        targeted = receive_semantics.get(
            "response_targeted_to_probe"
        )
        branch_preserved = bool(
            receive_semantics.get(
                "branch_preserved_with_downshift"
            )
        )
        warm_lower = bool(
            receive_semantics.get(
                "warm_lower_intensity_reply"
            )
        )

        downshift_magnitude = None
        steer_state = "UNKNOWN"
        status = "UNKNOWN_NO_DATA"

        if probe_domain != response_domain:
            steer_state = "UNKNOWN_INCOMPARABLE_DOMAIN"
            status = "UNKNOWN_INCOMPARABLE_DOMAIN"
        elif (
            probe["status"] != "CLASSIFIED"
            or response["status"] != "CLASSIFIED"
            or probe_rung is None
            or return_rung is None
        ):
            steer_state = "UNKNOWN"
            status = "UNKNOWN_NO_DATA"
        else:
            downshift_magnitude = int(probe_rung) - int(
                return_rung
            )
            if branch_preserved and downshift_magnitude <= 0:
                steer_state = "UNKNOWN_CONFLICT"
                status = "UNKNOWN_CONFLICT"
            elif downshift_magnitude > 0:
                if targeted is not True:
                    steer_state = "UNKNOWN_TARGETING"
                    status = "UNKNOWN_TARGETING"
                elif branch_preserved:
                    steer_state = "DOWNSHIFT_STEER"
                    status = "CLASSIFIED"
                else:
                    steer_state = (
                        "LOWER_INTENSITY_RETURN_NO_STEER_CREDIT"
                    )
                    status = "CLASSIFIED"
            else:
                steer_state = "NO_DOWNSHIFT"
                status = "CLASSIFIED"

        metadata = {
            "source_capability": "CAP-144",
            "source_contract_class":
                "REPEATED-BEHAVIOR",
            "source_cluster": "Live Wall 2026-09-24",
            "work_type": "ENGINE",
            "owner": "ActionSensor/SteerClassifier",
            "return_rung_persisted": True,
            "downshift_magnitude_persisted": True,
            "lower_intensity_alone_is_steer": False,
            "targeted_return_required_for_steer_credit":
                True,
            "branch_preservation_required_for_steer_credit":
                True,
            "warm_lower_reply_alone_is_steer": False,
            "same_or_higher_return_is_downshift": False,
            "cross_domain_rungs_directly_comparable": False,
            "steer_implies_rejection": False,
            "downshift_implies_rejection": False,
            "downshift_implies_reciprocity": False,
            "downshift_implies_escalation": False,
            "downshift_implies_consent": False,
            "downshift_implies_formal_selection": False,
            "receive_state_mutated": False,
            "receive_frontier_mutated": False,
            "expressive_frontier_mutated": False,
            "horizontal_agency_mutated": False,
            "wall_state_mutated": False,
            "relationship_state_mutated": False,
            "source_evidence_mutated": False,
            "live_lane_mutated": False,
            "historical_lane_mutated": False,
            "warm_lower_intensity_reply":
                warm_lower,
            "branch_preserved_with_downshift":
                branch_preserved,
            "response_targeted_to_probe":
                targeted,
        }
        source_manifest = {
            "receive_distinction": {
                "distinction_id":
                    distinction["distinction_id"],
                "probe_event_id":
                    distinction["probe_event_id"],
                "response_event_id":
                    distinction["response_event_id"],
                "receive_state":
                    distinction["receive_state"],
                "status": distinction["status"],
                "receive_semantics":
                    receive_semantics,
                "source_tier":
                    distinction["source_tier"],
                "source_manifest_sha256":
                    distinction[
                        "source_manifest_sha256"
                    ],
                "distinction_fingerprint":
                    distinction[
                        "distinction_fingerprint"
                    ],
            },
            "probe_assessment": probe,
            "response_assessment": response,
        }
        source_tier = self._branch_steer_source_tier(
            [distinction, probe, response]
        )
        return (
            distinction,
            probe,
            response,
            domain,
            source_tier,
            probe_rung,
            return_rung,
            downshift_magnitude,
            steer_state,
            status,
            source_manifest,
            metadata,
        )

    @staticmethod
    def _branch_steer_source_manifest_sha256(
        *,
        relation_id: str,
        receive_distinction_id: str,
        probe_assessment_id: str,
        response_assessment_id: str,
        source_manifest: dict[str, Any],
        domain: str | None,
        probe_rung: int | None,
        return_rung: int | None,
        downshift_magnitude: int | None,
        steer_state: str,
        status: str,
    ) -> str:
        return hashlib.sha256(
            _json(
                {
                    "relation_id": relation_id,
                    "receive_distinction_id":
                        receive_distinction_id,
                    "probe_assessment_id":
                        probe_assessment_id,
                    "response_assessment_id":
                        response_assessment_id,
                    "source_manifest":
                        source_manifest,
                    "domain": domain,
                    "probe_rung": probe_rung,
                    "return_rung": return_rung,
                    "downshift_magnitude":
                        downshift_magnitude,
                    "steer_state": steer_state,
                    "status": status,
                }
            ).encode("utf-8")
        ).hexdigest()

    @staticmethod
    def _branch_steer_fingerprint(
        *,
        source_manifest_sha256: str,
        source_tier: str,
        metadata: dict[str, Any],
    ) -> str:
        return hashlib.sha256(
            _json(
                {
                    "source_manifest_sha256":
                        source_manifest_sha256,
                    "source_tier": source_tier,
                    "metadata": metadata,
                }
            ).encode("utf-8")
        ).hexdigest()

    def classify_branch_steer(
        self,
        *,
        relation_id: str,
        receive_distinction_id: str,
        probe_assessment_id: str,
        response_assessment_id: str,
        note: str = "",
        actor: str = "system",
    ) -> dict[str, Any]:
        relation_id = _clean(relation_id, 300)
        (
            distinction,
            probe,
            response,
            domain,
            source_tier,
            probe_rung,
            return_rung,
            downshift_magnitude,
            steer_state,
            status,
            source_manifest,
            metadata,
        ) = self._branch_steer_projection(
            relation_id=relation_id,
            receive_distinction_id=
                receive_distinction_id,
            probe_assessment_id=probe_assessment_id,
            response_assessment_id=
                response_assessment_id,
        )
        source_hash = (
            self._branch_steer_source_manifest_sha256(
                relation_id=relation_id,
                receive_distinction_id=
                    distinction["distinction_id"],
                probe_assessment_id=
                    probe["assessment_id"],
                response_assessment_id=
                    response["assessment_id"],
                source_manifest=source_manifest,
                domain=domain,
                probe_rung=probe_rung,
                return_rung=return_rung,
                downshift_magnitude=
                    downshift_magnitude,
                steer_state=steer_state,
                status=status,
            )
        )
        fingerprint = self._branch_steer_fingerprint(
            source_manifest_sha256=source_hash,
            source_tier=source_tier,
            metadata=metadata,
        )

        with self.connect() as c:
            rows = c.execute(
                """
                SELECT *
                FROM action_branch_steer_classifications
                WHERE classification_fingerprint=?
                ORDER BY created_at ASC
                """,
                (fingerprint,),
            ).fetchall()
        for row in rows:
            item = self._branch_steer_item(row)
            verification = self.verify_branch_steer(
                item["classification_id"]
            )
            if not verification["ok"]:
                raise RuntimeError(
                    BRANCH_STEER_ERROR
                    + ": existing classification readback verification failed"
                )
            item["verification"] = verification
            item["deduplicated"] = True
            return item

        classification_id = (
            "rel-branch-steer-" + uuid.uuid4().hex
        )
        with self.connect() as c:
            c.execute(
                """
                INSERT INTO action_branch_steer_classifications(
                    classification_id,relation_id,
                    receive_distinction_id,
                    probe_assessment_id,response_assessment_id,
                    domain,source_tier,probe_rung,return_rung,
                    downshift_magnitude,steer_state,status,
                    source_manifest_json,
                    source_manifest_sha256,
                    classification_fingerprint,note,
                    metadata_json,created_at
                ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                """,
                (
                    classification_id,
                    relation_id,
                    distinction["distinction_id"],
                    probe["assessment_id"],
                    response["assessment_id"],
                    domain,
                    source_tier,
                    probe_rung,
                    return_rung,
                    downshift_magnitude,
                    steer_state,
                    status,
                    _json(source_manifest),
                    source_hash,
                    fingerprint,
                    _clean(note, 8000),
                    _json(metadata),
                    now(),
                ),
            )
            self._audit(
                c,
                relation_id,
                "BRANCH_STEER_CLASSIFIED",
                "action_steer",
                classification_id,
                actor=actor,
                payload={
                    "schema": BRANCH_STEER_SCHEMA,
                    "receive_distinction_id":
                        distinction["distinction_id"],
                    "domain": domain,
                    "probe_rung": probe_rung,
                    "return_rung": return_rung,
                    "downshift_magnitude":
                        downshift_magnitude,
                    "steer_state": steer_state,
                    "status": status,
                    "consent_inferred": False,
                    "escalation_inferred": False,
                },
            )
            row = c.execute(
                """
                SELECT *
                FROM action_branch_steer_classifications
                WHERE classification_id=?
                """,
                (classification_id,),
            ).fetchone()

        item = self._branch_steer_item(row)
        verification = self.verify_branch_steer(
            classification_id
        )
        if not verification["ok"]:
            raise RuntimeError(
                BRANCH_STEER_ERROR
                + ": classification readback verification failed"
            )
        item["verification"] = verification
        item["deduplicated"] = False
        return item

    def list_branch_steer_classifications(
        self,
        relation_id: str,
        *,
        limit: int = 200,
    ) -> list[dict[str, Any]]:
        relation_id = _clean(relation_id, 300)
        self.get_relation(relation_id)
        with self.connect() as c:
            rows = c.execute(
                """
                SELECT *
                FROM action_branch_steer_classifications
                WHERE relation_id=?
                ORDER BY created_at DESC
                LIMIT ?
                """,
                (
                    relation_id,
                    max(1, min(1000, int(limit))),
                ),
            ).fetchall()
        return [
            self._branch_steer_item(row)
            for row in rows
        ]

    def verify_branch_steer(
        self,
        classification_id: str,
    ) -> dict[str, Any]:
        classification_id = _clean(
            classification_id,
            300,
        )
        with self.connect() as c:
            row = c.execute(
                """
                SELECT *
                FROM action_branch_steer_classifications
                WHERE classification_id=?
                """,
                (classification_id,),
            ).fetchone()
        if row is None:
            return {
                "ok": False,
                "schema": BRANCH_STEER_SCHEMA,
                "errors": [
                    "missing_branch_steer_classification"
                ],
            }
        item = self._branch_steer_item(row)
        errors: list[str] = []
        try:
            (
                expected_distinction,
                expected_probe,
                expected_response,
                expected_domain,
                expected_tier,
                expected_probe_rung,
                expected_return_rung,
                expected_downshift,
                expected_state,
                expected_status,
                expected_manifest,
                expected_metadata,
            ) = self._branch_steer_projection(
                relation_id=item["relation_id"],
                receive_distinction_id=
                    item["receive_distinction_id"],
                probe_assessment_id=
                    item["probe_assessment_id"],
                response_assessment_id=
                    item["response_assessment_id"],
            )
        except (KeyError, RuntimeError, ValueError) as exc:
            return {
                "ok": False,
                "schema": BRANCH_STEER_SCHEMA,
                "classification_id": classification_id,
                "errors": [
                    "branch_steer_source_invalid"
                ],
                "detail": str(exc),
            }

        expected_hash = (
            self._branch_steer_source_manifest_sha256(
                relation_id=item["relation_id"],
                receive_distinction_id=
                    expected_distinction["distinction_id"],
                probe_assessment_id=
                    expected_probe["assessment_id"],
                response_assessment_id=
                    expected_response["assessment_id"],
                source_manifest=expected_manifest,
                domain=expected_domain,
                probe_rung=expected_probe_rung,
                return_rung=expected_return_rung,
                downshift_magnitude=
                    expected_downshift,
                steer_state=expected_state,
                status=expected_status,
            )
        )
        checks = (
            (
                item["domain"],
                expected_domain,
                "branch_steer_domain_mismatch",
            ),
            (
                item["source_tier"],
                expected_tier,
                "branch_steer_source_tier_mismatch",
            ),
            (
                item["probe_rung"],
                expected_probe_rung,
                "branch_steer_probe_rung_mismatch",
            ),
            (
                item["return_rung"],
                expected_return_rung,
                "branch_steer_return_rung_mismatch",
            ),
            (
                item["downshift_magnitude"],
                expected_downshift,
                "branch_steer_downshift_magnitude_mismatch",
            ),
            (
                item["steer_state"],
                expected_state,
                "branch_steer_state_mismatch",
            ),
            (
                item["status"],
                expected_status,
                "branch_steer_status_mismatch",
            ),
            (
                item["source_manifest"],
                expected_manifest,
                "branch_steer_source_manifest_mismatch",
            ),
            (
                item["metadata"],
                expected_metadata,
                "branch_steer_authority_boundary_mismatch",
            ),
            (
                item["source_manifest_sha256"],
                expected_hash,
                "branch_steer_source_manifest_hash_mismatch",
            ),
        )
        for actual, expected, error in checks:
            if actual != expected:
                errors.append(error)

        expected_fingerprint = (
            self._branch_steer_fingerprint(
                source_manifest_sha256=expected_hash,
                source_tier=expected_tier,
                metadata=expected_metadata,
            )
        )
        if (
            item["classification_fingerprint"]
            != expected_fingerprint
        ):
            errors.append(
                "branch_steer_fingerprint_mismatch"
            )

        return {
            "ok": not errors,
            "schema": BRANCH_STEER_SCHEMA,
            "owner": "ActionSensor/SteerClassifier",
            "classification_id": classification_id,
            "relation_id": item["relation_id"],
            "domain": item["domain"],
            "probe_rung": item["probe_rung"],
            "return_rung": item["return_rung"],
            "return_rung_code":
                item["return_rung_code"],
            "downshift_magnitude":
                item["downshift_magnitude"],
            "steer_state": item["steer_state"],
            "status": item["status"],
            "errors": errors,
            "authority": {
                "lower_intensity_alone_is_steer": False,
                "targeted_return_required_for_steer_credit":
                    True,
                "branch_preservation_required_for_steer_credit":
                    True,
                "downshift_implies_rejection": False,
                "downshift_implies_consent": False,
                "downshift_implies_escalation": False,
                "source_evidence_mutated": False,
            },
        }

    @staticmethod
    def _targeted_return_credit_item(
        row: sqlite3.Row,
    ) -> dict[str, Any]:
        item = dict(row)
        item["credit_allowed"] = bool(item["credit_allowed"])
        item["attribution_manifest"] = _decode(
            item.pop("attribution_manifest_json"),
            {},
        )
        item["source_manifest"] = _decode(
            item.pop("source_manifest_json"),
            {},
        )
        item["metadata"] = _decode(
            item.pop("metadata_json"),
            {},
        )
        item["schema"] = TARGETED_RETURN_CREDIT_SCHEMA
        item["owner"] = "EvidenceEngine/AttributionGuard"
        return item

    def _targeted_return_credit_event(
        self,
        *,
        relation_id: str,
        event_id: str | None,
        label: str,
        required: bool = False,
    ) -> dict[str, Any] | None:
        event_id = _clean(event_id, 300) if event_id else ""
        if not event_id:
            if required:
                raise ValueError(
                    TARGETED_RETURN_CREDIT_ERROR
                    + f": {label}_event_id is required"
                )
            return None
        with self.connect() as c:
            row = c.execute(
                """
                SELECT * FROM evidence_events
                WHERE relation_id=? AND event_id=?
                """,
                (relation_id, event_id),
            ).fetchone()
        if row is None:
            raise KeyError(event_id)
        return self._event(row)

    @staticmethod
    def _targeted_return_event_manifest(
        event: dict[str, Any] | None,
    ) -> dict[str, Any] | None:
        if event is None:
            return None
        return {
            "event_id": event["event_id"],
            "source_kind": event["source_kind"],
            "source_ref": event["source_ref"],
            "source_revision_id": event["source_revision_id"],
            "evidence_unit_id": event["evidence_unit_id"],
            "episode_id": event.get("episode_id"),
            "event_origin": event["event_origin"],
            "source_tier": event["source_tier"],
            "runtime_eligible": bool(event["runtime_eligible"]),
            "modality": event["modality"],
            "channel": event.get("channel"),
            "actor_person_id": event.get("actor_person_id"),
            "target_person_id": event.get("target_person_id"),
            "event_time": event["event_time"],
            "available_to_engine_at":
                event["available_to_engine_at"],
            "causal_parent_ids":
                list(event.get("causal_parent_ids") or []),
            "coverage": dict(event.get("coverage") or {}),
            "source_cursor": dict(
                event.get("source_cursor") or {}
            ),
        }

    @staticmethod
    def _targeted_return_attribution_manifest(
        attribution: dict[str, Any],
    ) -> dict[str, Any]:
        if not isinstance(attribution, dict):
            raise ValueError(
                TARGETED_RETURN_CREDIT_ERROR
                + ": attribution must be an object"
            )
        allowed = {
            "targeted_return_established",
            "observation_window_closed",
            "attribution_basis",
            "source_basis",
        }
        unknown = sorted(set(attribution) - allowed)
        if unknown:
            raise ValueError(
                TARGETED_RETURN_CREDIT_ERROR
                + ": unsupported attribution field(s): "
                + ",".join(unknown)
            )
        targeted = attribution.get(
            "targeted_return_established"
        )
        if targeted is not None and not isinstance(
            targeted,
            bool,
        ):
            raise ValueError(
                TARGETED_RETURN_CREDIT_ERROR
                + ": targeted_return_established must be boolean or null"
            )
        closed = attribution.get(
            "observation_window_closed",
            False,
        )
        if not isinstance(closed, bool):
            raise ValueError(
                TARGETED_RETURN_CREDIT_ERROR
                + ": observation_window_closed must be boolean"
            )
        basis = _clean(
            attribution.get("attribution_basis"),
            200,
        ).lower()
        allowed_basis = {
            "",
            "explicit_reply_link",
            "explicit_source_targeting",
            "source_closed_window_no_targeted_return",
            "reviewed_source_attribution",
            "unknown",
        }
        if basis not in allowed_basis:
            raise ValueError(
                TARGETED_RETURN_CREDIT_ERROR
                + ": unsupported attribution_basis"
            )
        source_basis = _clean(
            attribution.get("source_basis"),
            2000,
        )
        if targeted is not None and (
            not basis
            or basis == "unknown"
            or not source_basis
        ):
            raise ValueError(
                TARGETED_RETURN_CREDIT_ERROR
                + ": explicit targeting claims require attribution_basis and source_basis"
            )
        return {
            "targeted_return_established": targeted,
            "observation_window_closed": closed,
            "attribution_basis": basis or "unknown",
            "source_basis": source_basis or None,
        }

    @staticmethod
    def _targeted_return_credit_source_tier(
        events: list[dict[str, Any]],
    ) -> str:
        rank = {"tier1": 1, "tier2": 2, "tier3": 3}
        tiers = [
            str(item.get("source_tier") or "").lower()
            for item in events
        ]
        if not tiers or any(tier not in rank for tier in tiers):
            return "unknown"
        return max(tiers, key=lambda tier: rank[tier])

    def _targeted_return_credit_projection(
        self,
        *,
        relation_id: str,
        topic_event_id: str,
        return_event_id: str | None,
        transition_event_id: str | None,
        attribution: dict[str, Any],
    ) -> tuple[
        dict[str, Any],
        dict[str, Any] | None,
        dict[str, Any] | None,
        str,
        str,
        bool,
        str,
        dict[str, Any],
        dict[str, Any],
        dict[str, Any],
    ]:
        relation_id = _clean(relation_id, 300)
        if not relation_id:
            raise ValueError(
                TARGETED_RETURN_CREDIT_ERROR
                + ": relation_id is required"
            )
        self.get_relation(relation_id)
        topic = self._targeted_return_credit_event(
            relation_id=relation_id,
            event_id=topic_event_id,
            label="topic",
            required=True,
        )
        returned = self._targeted_return_credit_event(
            relation_id=relation_id,
            event_id=return_event_id,
            label="return",
        )
        transition = self._targeted_return_credit_event(
            relation_id=relation_id,
            event_id=transition_event_id,
            label="transition",
        )
        if returned and returned["event_id"] == topic["event_id"]:
            raise ValueError(
                TARGETED_RETURN_CREDIT_ERROR
                + ": return event must differ from topic event"
            )
        if transition and transition["event_id"] == topic["event_id"]:
            raise ValueError(
                TARGETED_RETURN_CREDIT_ERROR
                + ": transition event must differ from topic event"
            )
        normalized = self._targeted_return_attribution_manifest(
            attribution
        )
        targeted = normalized[
            "targeted_return_established"
        ]
        closed = bool(
            normalized["observation_window_closed"]
        )
        if closed and transition is None:
            raise ValueError(
                TARGETED_RETURN_CREDIT_ERROR
                + ": closed observation window requires transition_event_id"
            )

        attribution_state = "UNKNOWN_ATTRIBUTION"
        credit_state = "NO_CREDIT_UNKNOWN_ATTRIBUTION"
        credit_allowed = False
        status = "UNKNOWN_NO_DATA"

        if targeted is True:
            if returned is None:
                attribution_state = "TARGETING_CONFLICT"
                credit_state = "NO_CREDIT_CONFLICT"
                status = "UNKNOWN_CONFLICT"
            else:
                attribution_state = "TARGETED_RETURN_ESTABLISHED"
                credit_state = "TARGETED_RETURN_CREDIT_ELIGIBLE"
                credit_allowed = True
                status = "CLASSIFIED"
        elif targeted is False:
            attribution_state = "NO_TARGETED_RETURN_ESTABLISHED"
            if closed:
                credit_state = "NO_TARGETED_RETURN_NO_CREDIT"
                status = "CLASSIFIED"
            else:
                credit_state = "NO_CREDIT_UNRESOLVED_WINDOW"
                status = "UNKNOWN_INCOMPLETE_WINDOW"

        bound_events = [
            event
            for event in (topic, returned, transition)
            if event is not None
        ]
        source_tier = self._targeted_return_credit_source_tier(
            bound_events
        )
        source_manifest = {
            "topic_event":
                self._targeted_return_event_manifest(topic),
            "return_event":
                self._targeted_return_event_manifest(returned),
            "transition_event":
                self._targeted_return_event_manifest(transition),
        }
        metadata = {
            "source_capability": "CAP-145",
            "source_contract_class": "REPEATED-BEHAVIOR",
            "source_cluster": "Live Wall 2026-09-24",
            "work_type": "ENGINE",
            "owner": "EvidenceEngine/AttributionGuard",
            "targeted_return_required_for_rel_credit": True,
            "no_targeted_return_gets_rel_credit": False,
            "untargeted_return_gets_rel_credit": False,
            "unknown_attribution_defaults_to_credit": False,
            "credit_eligibility_mutates_rel_center": False,
            "credit_eligibility_implies_reciprocity": False,
            "credit_eligibility_implies_consent": False,
            "credit_eligibility_implies_formal_selection": False,
            "downstream_presentation_may_override": False,
            "source_evidence_mutated": False,
            "relationship_state_mutated": False,
            "wall_state_mutated": False,
            "historical_lane_mutated": False,
            "live_lane_mutated": False,
        }
        return (
            topic,
            returned,
            transition,
            source_tier,
            attribution_state,
            credit_allowed,
            status,
            normalized,
            source_manifest,
            {
                **metadata,
                "credit_state": credit_state,
            },
        )

    @staticmethod
    def _targeted_return_credit_source_manifest_sha256(
        *,
        relation_id: str,
        topic_event_id: str,
        return_event_id: str | None,
        transition_event_id: str | None,
        attribution_manifest: dict[str, Any],
        source_manifest: dict[str, Any],
        source_tier: str,
        attribution_state: str,
        credit_state: str,
        credit_allowed: bool,
        status: str,
    ) -> str:
        return hashlib.sha256(
            _json(
                {
                    "relation_id": relation_id,
                    "topic_event_id": topic_event_id,
                    "return_event_id": return_event_id,
                    "transition_event_id": transition_event_id,
                    "attribution_manifest":
                        attribution_manifest,
                    "source_manifest": source_manifest,
                    "source_tier": source_tier,
                    "attribution_state": attribution_state,
                    "credit_state": credit_state,
                    "credit_allowed": credit_allowed,
                    "status": status,
                }
            ).encode("utf-8")
        ).hexdigest()

    @staticmethod
    def _targeted_return_credit_fingerprint(
        *,
        source_manifest_sha256: str,
        metadata: dict[str, Any],
    ) -> str:
        return hashlib.sha256(
            _json(
                {
                    "source_manifest_sha256":
                        source_manifest_sha256,
                    "metadata": metadata,
                }
            ).encode("utf-8")
        ).hexdigest()

    def classify_targeted_return_credit(
        self,
        *,
        relation_id: str,
        topic_event_id: str,
        attribution: dict[str, Any],
        return_event_id: str | None = None,
        transition_event_id: str | None = None,
        note: str = "",
        actor: str = "system",
    ) -> dict[str, Any]:
        (
            topic,
            returned,
            transition,
            source_tier,
            attribution_state,
            credit_allowed,
            status,
            attribution_manifest,
            source_manifest,
            metadata,
        ) = self._targeted_return_credit_projection(
            relation_id=relation_id,
            topic_event_id=topic_event_id,
            return_event_id=return_event_id,
            transition_event_id=transition_event_id,
            attribution=attribution,
        )
        credit_state = metadata["credit_state"]
        source_hash = (
            self._targeted_return_credit_source_manifest_sha256(
                relation_id=relation_id,
                topic_event_id=topic["event_id"],
                return_event_id=(
                    returned["event_id"]
                    if returned is not None
                    else None
                ),
                transition_event_id=(
                    transition["event_id"]
                    if transition is not None
                    else None
                ),
                attribution_manifest=attribution_manifest,
                source_manifest=source_manifest,
                source_tier=source_tier,
                attribution_state=attribution_state,
                credit_state=credit_state,
                credit_allowed=credit_allowed,
                status=status,
            )
        )
        fingerprint = (
            self._targeted_return_credit_fingerprint(
                source_manifest_sha256=source_hash,
                metadata=metadata,
            )
        )

        with self.connect() as c:
            rows = c.execute(
                """
                SELECT *
                FROM evidence_targeted_return_credit_guards
                WHERE guard_fingerprint=?
                ORDER BY created_at ASC
                """,
                (fingerprint,),
            ).fetchall()
        for row in rows:
            item = self._targeted_return_credit_item(row)
            verification = self.verify_targeted_return_credit(
                item["guard_id"]
            )
            if not verification["ok"]:
                raise RuntimeError(
                    TARGETED_RETURN_CREDIT_ERROR
                    + ": existing guard readback verification failed"
                )
            item["verification"] = verification
            item["deduplicated"] = True
            return item

        guard_id = "rel-targeted-return-credit-" + uuid.uuid4().hex
        with self.connect() as c:
            c.execute(
                """
                INSERT INTO evidence_targeted_return_credit_guards(
                    guard_id,relation_id,topic_event_id,
                    return_event_id,transition_event_id,source_tier,
                    attribution_state,credit_state,credit_allowed,status,
                    attribution_manifest_json,source_manifest_json,
                    source_manifest_sha256,guard_fingerprint,note,
                    metadata_json,created_at
                ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                """,
                (
                    guard_id,
                    relation_id,
                    topic["event_id"],
                    (
                        returned["event_id"]
                        if returned is not None
                        else None
                    ),
                    (
                        transition["event_id"]
                        if transition is not None
                        else None
                    ),
                    source_tier,
                    attribution_state,
                    credit_state,
                    1 if credit_allowed else 0,
                    status,
                    _json(attribution_manifest),
                    _json(source_manifest),
                    source_hash,
                    fingerprint,
                    _clean(note, 8000),
                    _json(metadata),
                    now(),
                ),
            )
            self._audit(
                c,
                relation_id,
                "TARGETED_RETURN_CREDIT_GUARDED",
                "evidence_attribution",
                guard_id,
                actor=actor,
                payload={
                    "schema":
                        TARGETED_RETURN_CREDIT_SCHEMA,
                    "topic_event_id": topic["event_id"],
                    "return_event_id": (
                        returned["event_id"]
                        if returned is not None
                        else None
                    ),
                    "transition_event_id": (
                        transition["event_id"]
                        if transition is not None
                        else None
                    ),
                    "attribution_state": attribution_state,
                    "credit_state": credit_state,
                    "credit_allowed": credit_allowed,
                    "status": status,
                    "relationship_state_mutated": False,
                    "source_evidence_mutated": False,
                },
            )
            row = c.execute(
                """
                SELECT *
                FROM evidence_targeted_return_credit_guards
                WHERE guard_id=?
                """,
                (guard_id,),
            ).fetchone()

        item = self._targeted_return_credit_item(row)
        verification = self.verify_targeted_return_credit(
            guard_id
        )
        if not verification["ok"]:
            raise RuntimeError(
                TARGETED_RETURN_CREDIT_ERROR
                + ": guard readback verification failed"
            )
        item["verification"] = verification
        item["deduplicated"] = False
        return item

    def list_targeted_return_credit_guards(
        self,
        relation_id: str,
        *,
        limit: int = 200,
    ) -> list[dict[str, Any]]:
        relation_id = _clean(relation_id, 300)
        self.get_relation(relation_id)
        with self.connect() as c:
            rows = c.execute(
                """
                SELECT *
                FROM evidence_targeted_return_credit_guards
                WHERE relation_id=?
                ORDER BY created_at DESC
                LIMIT ?
                """,
                (
                    relation_id,
                    max(1, min(1000, int(limit))),
                ),
            ).fetchall()
        return [
            self._targeted_return_credit_item(row)
            for row in rows
        ]

    def verify_targeted_return_credit(
        self,
        guard_id: str,
    ) -> dict[str, Any]:
        guard_id = _clean(guard_id, 300)
        with self.connect() as c:
            row = c.execute(
                """
                SELECT *
                FROM evidence_targeted_return_credit_guards
                WHERE guard_id=?
                """,
                (guard_id,),
            ).fetchone()
        if row is None:
            return {
                "ok": False,
                "schema": TARGETED_RETURN_CREDIT_SCHEMA,
                "errors": ["missing_targeted_return_credit_guard"],
            }
        item = self._targeted_return_credit_item(row)
        errors: list[str] = []
        try:
            (
                topic,
                returned,
                transition,
                expected_tier,
                expected_attribution_state,
                expected_credit_allowed,
                expected_status,
                expected_attribution,
                expected_source_manifest,
                expected_metadata,
            ) = self._targeted_return_credit_projection(
                relation_id=item["relation_id"],
                topic_event_id=item["topic_event_id"],
                return_event_id=item["return_event_id"],
                transition_event_id=item["transition_event_id"],
                attribution=item["attribution_manifest"],
            )
        except (KeyError, RuntimeError, ValueError) as exc:
            return {
                "ok": False,
                "schema": TARGETED_RETURN_CREDIT_SCHEMA,
                "guard_id": guard_id,
                "errors": [
                    "targeted_return_credit_source_invalid"
                ],
                "detail": str(exc),
            }
        expected_credit_state = expected_metadata[
            "credit_state"
        ]
        expected_hash = (
            self._targeted_return_credit_source_manifest_sha256(
                relation_id=item["relation_id"],
                topic_event_id=topic["event_id"],
                return_event_id=(
                    returned["event_id"]
                    if returned is not None
                    else None
                ),
                transition_event_id=(
                    transition["event_id"]
                    if transition is not None
                    else None
                ),
                attribution_manifest=expected_attribution,
                source_manifest=expected_source_manifest,
                source_tier=expected_tier,
                attribution_state=expected_attribution_state,
                credit_state=expected_credit_state,
                credit_allowed=expected_credit_allowed,
                status=expected_status,
            )
        )
        checks = (
            (
                item["source_tier"],
                expected_tier,
                "targeted_return_credit_source_tier_mismatch",
            ),
            (
                item["attribution_state"],
                expected_attribution_state,
                "targeted_return_credit_attribution_state_mismatch",
            ),
            (
                item["credit_state"],
                expected_credit_state,
                "targeted_return_credit_state_mismatch",
            ),
            (
                item["credit_allowed"],
                expected_credit_allowed,
                "targeted_return_credit_allowed_mismatch",
            ),
            (
                item["status"],
                expected_status,
                "targeted_return_credit_status_mismatch",
            ),
            (
                item["attribution_manifest"],
                expected_attribution,
                "targeted_return_credit_attribution_manifest_mismatch",
            ),
            (
                item["source_manifest"],
                expected_source_manifest,
                "targeted_return_credit_source_manifest_mismatch",
            ),
            (
                item["metadata"],
                expected_metadata,
                "targeted_return_credit_authority_boundary_mismatch",
            ),
            (
                item["source_manifest_sha256"],
                expected_hash,
                "targeted_return_credit_source_manifest_hash_mismatch",
            ),
        )
        for actual, expected, error in checks:
            if actual != expected:
                errors.append(error)
        expected_fingerprint = (
            self._targeted_return_credit_fingerprint(
                source_manifest_sha256=expected_hash,
                metadata=expected_metadata,
            )
        )
        if item["guard_fingerprint"] != expected_fingerprint:
            errors.append(
                "targeted_return_credit_fingerprint_mismatch"
            )
        return {
            "ok": not errors,
            "schema": TARGETED_RETURN_CREDIT_SCHEMA,
            "owner": "EvidenceEngine/AttributionGuard",
            "guard_id": guard_id,
            "relation_id": item["relation_id"],
            "topic_event_id": item["topic_event_id"],
            "return_event_id": item["return_event_id"],
            "transition_event_id": item["transition_event_id"],
            "attribution_state": item["attribution_state"],
            "credit_state": item["credit_state"],
            "credit_allowed": item["credit_allowed"],
            "status": item["status"],
            "errors": errors,
            "authority": {
                "targeted_return_required_for_rel_credit": True,
                "no_targeted_return_gets_rel_credit": False,
                "unknown_attribution_defaults_to_credit": False,
                "credit_eligibility_mutates_rel_center": False,
                "presentation_may_override": False,
                "source_evidence_mutated": False,
            },
        }

    @staticmethod
    def _domain_separation_item(
        row: sqlite3.Row,
    ) -> dict[str, Any]:
        item = dict(row)
        item["r_strengthening_supported"] = bool(
            item["r_strengthening_supported"]
        )
        item["s_escalation_supported"] = bool(
            item["s_escalation_supported"]
        )
        item["semantics"] = _decode(
            item.pop("semantics_json"),
            {},
        )
        item["source_manifest"] = _decode(
            item.pop("source_manifest_json"),
            {},
        )
        item["metadata"] = _decode(
            item.pop("metadata_json"),
            {},
        )
        item["r_rung_code"] = (
            "R" + str(item["r_rung"])
            if item["r_rung"] is not None
            else None
        )
        item["s_rung_code"] = (
            "S" + str(item["s_rung"])
            if item["s_rung"] is not None
            else None
        )
        item["schema"] = DOMAIN_SEPARATION_SCHEMA
        item["owner"] = "ActionSensor/DomainSeparation"
        return item

    @staticmethod
    def _domain_separation_semantics_manifest(
        semantics: dict[str, Any],
    ) -> dict[str, Any]:
        if not isinstance(semantics, dict):
            raise ValueError(
                DOMAIN_SEPARATION_ERROR
                + ": domain_semantics must be an object"
            )
        allowed = {
            "comfort_cuddle_context",
            "explicit_cuddle_need_or_selection",
            "source_basis",
        }
        unknown = sorted(set(semantics) - allowed)
        if unknown:
            raise ValueError(
                DOMAIN_SEPARATION_ERROR
                + ": unsupported domain semantic(s): "
                + ",".join(unknown)
            )
        normalized: dict[str, Any] = {
            "comfort_cuddle_context": None,
            "explicit_cuddle_need_or_selection": None,
            "source_basis": None,
        }
        for key in (
            "comfort_cuddle_context",
            "explicit_cuddle_need_or_selection",
        ):
            if key not in semantics:
                continue
            value = semantics[key]
            if value is None:
                continue
            if not isinstance(value, bool):
                raise ValueError(
                    DOMAIN_SEPARATION_ERROR
                    + f": {key} must be boolean"
                )
            normalized[key] = value
        if "source_basis" in semantics:
            basis = _clean(semantics.get("source_basis"), 2000)
            normalized["source_basis"] = basis or None
        if (
            normalized["comfort_cuddle_context"] is not None
            or normalized["explicit_cuddle_need_or_selection"]
            is not None
        ) and not normalized["source_basis"]:
            raise ValueError(
                DOMAIN_SEPARATION_ERROR
                + ": explicit domain semantics require source_basis"
            )
        return normalized

    @staticmethod
    def _domain_separation_source_tier(
        assessments: list[dict[str, Any]],
    ) -> str:
        rank = {"tier1": 1, "tier2": 2, "tier3": 3}
        tiers = [
            str(item.get("source_tier") or "").lower()
            for item in assessments
        ]
        if not tiers or any(tier not in rank for tier in tiers):
            return "unknown"
        return max(tiers, key=lambda tier: rank[tier])

    def _domain_separation_projection(
        self,
        *,
        relation_id: str,
        r_assessment_id: str,
        s_assessment_id: str,
        domain_semantics: dict[str, Any],
    ) -> tuple[
        dict[str, Any],
        dict[str, Any],
        str,
        int | None,
        int | None,
        str,
        bool,
        bool,
        str,
        dict[str, Any],
        dict[str, Any],
        dict[str, Any],
    ]:
        relation_id = _clean(relation_id, 300)
        if not relation_id:
            raise ValueError(
                DOMAIN_SEPARATION_ERROR
                + ": relation_id is required"
            )
        self.get_relation(relation_id)
        r_source = self._escalation_ladder_assessment(
            relation_id=relation_id,
            assessment_id=r_assessment_id,
        )
        s_source = self._escalation_ladder_assessment(
            relation_id=relation_id,
            assessment_id=s_assessment_id,
        )
        if r_source["domain"] != "R":
            raise ValueError(
                DOMAIN_SEPARATION_ERROR
                + ": r_assessment_id must reference an R assessment"
            )
        if s_source["domain"] != "S":
            raise ValueError(
                DOMAIN_SEPARATION_ERROR
                + ": s_assessment_id must reference an S assessment"
            )
        if r_source["event_id"] != s_source["event_id"]:
            raise ValueError(
                DOMAIN_SEPARATION_ERROR
                + ": R and S assessments must classify the same event"
            )
        if (
            r_source.get("actor_person_id")
            != s_source.get("actor_person_id")
            or r_source.get("target_person_id")
            != s_source.get("target_person_id")
        ):
            raise ValueError(
                DOMAIN_SEPARATION_ERROR
                + ": R and S assessment actor/target bindings must match"
            )
        semantics = self._domain_separation_semantics_manifest(
            domain_semantics
        )
        source_tier = self._domain_separation_source_tier(
            [r_source, s_source]
        )
        r_rung = r_source["selected_rung"]
        s_rung = s_source["selected_rung"]
        context = semantics["comfort_cuddle_context"]
        explicit_need = semantics[
            "explicit_cuddle_need_or_selection"
        ]

        domain_state = "UNKNOWN_NO_DATA"
        r_strengthening = False
        s_escalation = False
        status = "UNKNOWN_NO_DATA"

        if (
            r_source["status"] != "CLASSIFIED"
            or s_source["status"] != "CLASSIFIED"
            or r_rung is None
            or s_rung is None
        ):
            pass
        elif context is not True or explicit_need is not True:
            domain_state = "UNKNOWN_CONTEXT"
            status = "UNKNOWN_CONTEXT"
        else:
            r_strengthening = int(r_rung) >= 4
            s_escalation = int(s_rung) > 0
            if r_strengthening and not s_escalation:
                domain_state = "R_STRENGTHENS_S_HOLDS"
                status = "CLASSIFIED"
            elif r_strengthening and s_escalation:
                domain_state = "R_AND_S_ACTIVITY_PRESENT"
                status = "CLASSIFIED"
            elif not r_strengthening and s_escalation:
                domain_state = "S_ACTIVITY_WITHOUT_R_STRENGTHENING"
                status = "CLASSIFIED"
            else:
                domain_state = "NO_DOMAIN_STRENGTHENING"
                status = "CLASSIFIED"

        source_manifest = {
            "r_assessment": r_source,
            "s_assessment": s_source,
        }
        metadata = {
            "source_capability": "CAP-258",
            "source_contract_class": "EXPLICIT-HISTORICAL-RULE",
            "source_cluster": "Historical manual reinforcement",
            "work_type": "ENGINE",
            "owner": "ActionSensor/DomainSeparation",
            "same_event_domain_comparison_required": True,
            "r_strengthening_threshold": "R4_or_higher",
            "s_hold_definition": "S0",
            "comfort_cuddle_can_strengthen_r": True,
            "comfort_cuddle_implies_s_escalation": False,
            "r_strengthening_implies_s_escalation": False,
            "r_strengthening_implies_real_world_enactment": False,
            "r_strengthening_implies_future_physical_consent": False,
            "r_strengthening_implies_formal_selection": False,
            "s_hold_implies_future_physical_consent": False,
            "r_center_mutated": False,
            "s_center_mutated": False,
            "relationship_state_mutated": False,
            "source_evidence_mutated": False,
            "live_lane_mutated": False,
            "historical_lane_mutated": False,
        }
        return (
            r_source,
            s_source,
            source_tier,
            r_rung,
            s_rung,
            domain_state,
            r_strengthening,
            s_escalation,
            status,
            semantics,
            source_manifest,
            metadata,
        )

    @staticmethod
    def _domain_separation_source_manifest_sha256(
        *,
        relation_id: str,
        event_id: str,
        r_assessment_id: str,
        s_assessment_id: str,
        source_tier: str,
        r_rung: int | None,
        s_rung: int | None,
        domain_state: str,
        r_strengthening_supported: bool,
        s_escalation_supported: bool,
        status: str,
        semantics: dict[str, Any],
        source_manifest: dict[str, Any],
    ) -> str:
        return hashlib.sha256(
            _json(
                {
                    "relation_id": relation_id,
                    "event_id": event_id,
                    "r_assessment_id": r_assessment_id,
                    "s_assessment_id": s_assessment_id,
                    "source_tier": source_tier,
                    "r_rung": r_rung,
                    "s_rung": s_rung,
                    "domain_state": domain_state,
                    "r_strengthening_supported":
                        r_strengthening_supported,
                    "s_escalation_supported":
                        s_escalation_supported,
                    "status": status,
                    "semantics": semantics,
                    "source_manifest": source_manifest,
                }
            ).encode("utf-8")
        ).hexdigest()

    @staticmethod
    def _domain_separation_fingerprint(
        *,
        source_manifest_sha256: str,
        metadata: dict[str, Any],
    ) -> str:
        return hashlib.sha256(
            _json(
                {
                    "source_manifest_sha256":
                        source_manifest_sha256,
                    "metadata": metadata,
                }
            ).encode("utf-8")
        ).hexdigest()

    def classify_domain_separation(
        self,
        *,
        relation_id: str,
        r_assessment_id: str,
        s_assessment_id: str,
        domain_semantics: dict[str, Any],
        note: str = "",
        actor: str = "system",
    ) -> dict[str, Any]:
        (
            r_source,
            s_source,
            source_tier,
            r_rung,
            s_rung,
            domain_state,
            r_strengthening,
            s_escalation,
            status,
            semantics,
            source_manifest,
            metadata,
        ) = self._domain_separation_projection(
            relation_id=relation_id,
            r_assessment_id=r_assessment_id,
            s_assessment_id=s_assessment_id,
            domain_semantics=domain_semantics,
        )
        event_id = r_source["event_id"]
        source_hash = (
            self._domain_separation_source_manifest_sha256(
                relation_id=relation_id,
                event_id=event_id,
                r_assessment_id=r_source["assessment_id"],
                s_assessment_id=s_source["assessment_id"],
                source_tier=source_tier,
                r_rung=r_rung,
                s_rung=s_rung,
                domain_state=domain_state,
                r_strengthening_supported=r_strengthening,
                s_escalation_supported=s_escalation,
                status=status,
                semantics=semantics,
                source_manifest=source_manifest,
            )
        )
        fingerprint = self._domain_separation_fingerprint(
            source_manifest_sha256=source_hash,
            metadata=metadata,
        )

        with self.connect() as c:
            rows = c.execute(
                """
                SELECT *
                FROM action_domain_separation_assessments
                WHERE assessment_fingerprint=?
                ORDER BY created_at ASC
                """,
                (fingerprint,),
            ).fetchall()
        for row in rows:
            item = self._domain_separation_item(row)
            verification = self.verify_domain_separation(
                item["assessment_id"]
            )
            if not verification["ok"]:
                raise RuntimeError(
                    DOMAIN_SEPARATION_ERROR
                    + ": existing assessment readback verification failed"
                )
            item["verification"] = verification
            item["deduplicated"] = True
            return item

        assessment_id = (
            "rel-domain-separation-" + uuid.uuid4().hex
        )
        with self.connect() as c:
            c.execute(
                """
                INSERT INTO action_domain_separation_assessments(
                    assessment_id,relation_id,event_id,
                    r_assessment_id,s_assessment_id,source_tier,
                    r_rung,s_rung,domain_state,
                    r_strengthening_supported,s_escalation_supported,
                    status,semantics_json,source_manifest_json,
                    source_manifest_sha256,assessment_fingerprint,
                    note,metadata_json,created_at
                ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                """,
                (
                    assessment_id,
                    relation_id,
                    event_id,
                    r_source["assessment_id"],
                    s_source["assessment_id"],
                    source_tier,
                    r_rung,
                    s_rung,
                    domain_state,
                    1 if r_strengthening else 0,
                    1 if s_escalation else 0,
                    status,
                    _json(semantics),
                    _json(source_manifest),
                    source_hash,
                    fingerprint,
                    _clean(note, 8000),
                    _json(metadata),
                    now(),
                ),
            )
            self._audit(
                c,
                relation_id,
                "ACTION_DOMAIN_SEPARATION_CLASSIFIED",
                "action_domain_separation",
                assessment_id,
                actor=actor,
                payload={
                    "schema": DOMAIN_SEPARATION_SCHEMA,
                    "event_id": event_id,
                    "r_rung": r_rung,
                    "s_rung": s_rung,
                    "domain_state": domain_state,
                    "r_strengthening_supported": r_strengthening,
                    "s_escalation_supported": s_escalation,
                    "status": status,
                    "real_world_physical_consent_inferred": False,
                    "formal_selection_inferred": False,
                },
            )
            row = c.execute(
                """
                SELECT *
                FROM action_domain_separation_assessments
                WHERE assessment_id=?
                """,
                (assessment_id,),
            ).fetchone()

        item = self._domain_separation_item(row)
        verification = self.verify_domain_separation(
            assessment_id
        )
        if not verification["ok"]:
            raise RuntimeError(
                DOMAIN_SEPARATION_ERROR
                + ": assessment readback verification failed"
            )
        item["verification"] = verification
        item["deduplicated"] = False
        return item

    def list_domain_separation_assessments(
        self,
        relation_id: str,
        *,
        limit: int = 200,
    ) -> list[dict[str, Any]]:
        relation_id = _clean(relation_id, 300)
        self.get_relation(relation_id)
        with self.connect() as c:
            rows = c.execute(
                """
                SELECT *
                FROM action_domain_separation_assessments
                WHERE relation_id=?
                ORDER BY created_at DESC
                LIMIT ?
                """,
                (
                    relation_id,
                    max(1, min(1000, int(limit))),
                ),
            ).fetchall()
        return [
            self._domain_separation_item(row)
            for row in rows
        ]

    def verify_domain_separation(
        self,
        assessment_id: str,
    ) -> dict[str, Any]:
        assessment_id = _clean(assessment_id, 300)
        with self.connect() as c:
            row = c.execute(
                """
                SELECT *
                FROM action_domain_separation_assessments
                WHERE assessment_id=?
                """,
                (assessment_id,),
            ).fetchone()
        if row is None:
            return {
                "ok": False,
                "schema": DOMAIN_SEPARATION_SCHEMA,
                "errors": ["missing_domain_separation_assessment"],
            }
        item = self._domain_separation_item(row)
        errors: list[str] = []
        try:
            (
                r_source,
                s_source,
                expected_tier,
                expected_r_rung,
                expected_s_rung,
                expected_state,
                expected_r_strengthening,
                expected_s_escalation,
                expected_status,
                expected_semantics,
                expected_source_manifest,
                expected_metadata,
            ) = self._domain_separation_projection(
                relation_id=item["relation_id"],
                r_assessment_id=item["r_assessment_id"],
                s_assessment_id=item["s_assessment_id"],
                domain_semantics=item["semantics"],
            )
        except (KeyError, RuntimeError, ValueError) as exc:
            return {
                "ok": False,
                "schema": DOMAIN_SEPARATION_SCHEMA,
                "assessment_id": assessment_id,
                "errors": ["domain_separation_source_invalid"],
                "detail": str(exc),
            }
        expected_hash = (
            self._domain_separation_source_manifest_sha256(
                relation_id=item["relation_id"],
                event_id=r_source["event_id"],
                r_assessment_id=r_source["assessment_id"],
                s_assessment_id=s_source["assessment_id"],
                source_tier=expected_tier,
                r_rung=expected_r_rung,
                s_rung=expected_s_rung,
                domain_state=expected_state,
                r_strengthening_supported=
                    expected_r_strengthening,
                s_escalation_supported=
                    expected_s_escalation,
                status=expected_status,
                semantics=expected_semantics,
                source_manifest=expected_source_manifest,
            )
        )
        checks = (
            (
                item["event_id"],
                r_source["event_id"],
                "domain_separation_event_mismatch",
            ),
            (
                item["source_tier"],
                expected_tier,
                "domain_separation_source_tier_mismatch",
            ),
            (
                item["r_rung"],
                expected_r_rung,
                "domain_separation_r_rung_mismatch",
            ),
            (
                item["s_rung"],
                expected_s_rung,
                "domain_separation_s_rung_mismatch",
            ),
            (
                item["domain_state"],
                expected_state,
                "domain_separation_state_mismatch",
            ),
            (
                item["r_strengthening_supported"],
                expected_r_strengthening,
                "domain_separation_r_strengthening_mismatch",
            ),
            (
                item["s_escalation_supported"],
                expected_s_escalation,
                "domain_separation_s_escalation_mismatch",
            ),
            (
                item["status"],
                expected_status,
                "domain_separation_status_mismatch",
            ),
            (
                item["semantics"],
                expected_semantics,
                "domain_separation_semantics_mismatch",
            ),
            (
                item["source_manifest"],
                expected_source_manifest,
                "domain_separation_source_manifest_mismatch",
            ),
            (
                item["metadata"],
                expected_metadata,
                "domain_separation_authority_boundary_mismatch",
            ),
            (
                item["source_manifest_sha256"],
                expected_hash,
                "domain_separation_source_manifest_hash_mismatch",
            ),
        )
        for actual, expected, error in checks:
            if actual != expected:
                errors.append(error)
        expected_fingerprint = (
            self._domain_separation_fingerprint(
                source_manifest_sha256=expected_hash,
                metadata=expected_metadata,
            )
        )
        if item["assessment_fingerprint"] != expected_fingerprint:
            errors.append(
                "domain_separation_fingerprint_mismatch"
            )
        return {
            "ok": not errors,
            "schema": DOMAIN_SEPARATION_SCHEMA,
            "owner": "ActionSensor/DomainSeparation",
            "assessment_id": assessment_id,
            "relation_id": item["relation_id"],
            "event_id": item["event_id"],
            "r_rung": item["r_rung"],
            "r_rung_code": item["r_rung_code"],
            "s_rung": item["s_rung"],
            "s_rung_code": item["s_rung_code"],
            "domain_state": item["domain_state"],
            "r_strengthening_supported":
                item["r_strengthening_supported"],
            "s_escalation_supported":
                item["s_escalation_supported"],
            "status": item["status"],
            "errors": errors,
            "authority": {
                "comfort_cuddle_implies_s_escalation": False,
                "r_strengthening_implies_future_physical_consent":
                    False,
                "r_strengthening_implies_formal_selection": False,
                "r_center_mutated": False,
                "s_center_mutated": False,
                "source_evidence_mutated": False,
            },
        }

    @staticmethod
    def _shared_time_agency_item(
        row: sqlite3.Row,
    ) -> dict[str, Any]:
        item = dict(row)
        item["agency_strength_supported"] = bool(
            item["agency_strength_supported"]
        )
        item["selection_proxy_supported"] = bool(
            item["selection_proxy_supported"]
        )
        item["semantics"] = _decode(
            item.pop("semantics_json"),
            {},
        )
        item["source_manifest"] = _decode(
            item.pop("source_manifest_json"),
            {},
        )
        item["metadata"] = _decode(
            item.pop("metadata_json"),
            {},
        )
        item["schema"] = SHARED_TIME_AGENCY_SCHEMA
        item["owner"] = "ActionSensor/Agency"
        return item

    @staticmethod
    def _shared_time_agency_semantics_manifest(
        semantics: dict[str, Any],
    ) -> dict[str, Any]:
        if not isinstance(semantics, dict):
            raise ValueError(
                SHARED_TIME_AGENCY_ERROR
                + ": agency_semantics must be an object"
            )
        allowed = {
            "independent_autonomous",
            "shared_time_constraint_tracking",
            "explicit_dyadic_time_complaint",
            "source_basis",
        }
        unknown = sorted(set(semantics) - allowed)
        if unknown:
            raise ValueError(
                SHARED_TIME_AGENCY_ERROR
                + ": unsupported agency semantic(s): "
                + ",".join(unknown)
            )
        normalized: dict[str, Any] = {
            "independent_autonomous": None,
            "shared_time_constraint_tracking": None,
            "explicit_dyadic_time_complaint": None,
            "source_basis": None,
        }
        for key in (
            "independent_autonomous",
            "shared_time_constraint_tracking",
            "explicit_dyadic_time_complaint",
        ):
            if key not in semantics:
                continue
            value = semantics[key]
            if value is None:
                continue
            if not isinstance(value, bool):
                raise ValueError(
                    SHARED_TIME_AGENCY_ERROR
                    + f": {key} must be boolean"
                )
            normalized[key] = value
        if "source_basis" in semantics:
            basis = _clean(
                semantics.get("source_basis"),
                2000,
            )
            normalized["source_basis"] = basis or None
        if any(
            normalized[key] is not None
            for key in (
                "independent_autonomous",
                "shared_time_constraint_tracking",
                "explicit_dyadic_time_complaint",
            )
        ) and not normalized["source_basis"]:
            raise ValueError(
                SHARED_TIME_AGENCY_ERROR
                + ": explicit agency semantics require source_basis"
            )
        return normalized

    def _shared_time_agency_projection(
        self,
        *,
        relation_id: str,
        event_id: str,
        agency_semantics: dict[str, Any],
    ) -> tuple[
        dict[str, Any],
        str,
        str | None,
        str,
        str,
        bool,
        bool,
        str,
        dict[str, Any],
        dict[str, Any],
        dict[str, Any],
    ]:
        relation_id = _clean(relation_id, 300)
        event_id = _clean(event_id, 300)
        if not relation_id or not event_id:
            raise ValueError(
                SHARED_TIME_AGENCY_ERROR
                + ": relation_id and event_id are required"
            )
        relation = self.get_relation(relation_id)
        with self.connect() as c:
            row = c.execute(
                """
                SELECT * FROM evidence_events
                WHERE relation_id=? AND event_id=?
                """,
                (relation_id, event_id),
            ).fetchone()
        if row is None:
            raise KeyError(event_id)
        event = self._event(row)
        actor_person_id = _clean(
            event.get("actor_person_id"),
            300,
        )
        target_person_id = (
            _clean(event.get("target_person_id"), 300)
            or None
        )
        participants = {
            str(relation["person_a_id"]),
            str(relation["person_b_id"]),
        }
        if actor_person_id not in participants:
            raise ValueError(
                SHARED_TIME_AGENCY_ERROR
                + ": event actor must be a relation participant"
            )
        if (
            target_person_id is not None
            and target_person_id not in participants
        ):
            raise ValueError(
                SHARED_TIME_AGENCY_ERROR
                + ": event target must be a relation participant"
            )
        semantics = (
            self._shared_time_agency_semantics_manifest(
                agency_semantics
            )
        )
        independent = semantics["independent_autonomous"]
        tracking = semantics[
            "shared_time_constraint_tracking"
        ]
        complaint = semantics[
            "explicit_dyadic_time_complaint"
        ]

        agency_state = "UNKNOWN_NO_DATA"
        agency_strength = False
        selection_proxy = False
        status = "UNKNOWN_NO_DATA"
        if (
            independent is None
            or tracking is None
            or complaint is None
        ):
            pass
        elif independent is not True:
            agency_state = "NO_AUTONOMOUS_AGENCY_CREDIT"
            status = "CLASSIFIED"
        elif tracking is not True or complaint is not True:
            agency_state = "NO_SHARED_TIME_AGENCY_SIGNAL"
            status = "CLASSIFIED"
        else:
            agency_state = (
                "AUTONOMOUS_SHARED_TIME_AGENCY_SUPPORTED"
            )
            agency_strength = True
            selection_proxy = True
            status = "CLASSIFIED"

        source_manifest = {
            "event_id": event["event_id"],
            "source_kind": event["source_kind"],
            "source_ref": event["source_ref"],
            "source_revision_id":
                event.get("source_revision_id"),
            "evidence_unit_id":
                event.get("evidence_unit_id"),
            "event_time": event["event_time"],
            "available_to_engine_at":
                event["available_to_engine_at"],
            "source_tier": event["source_tier"],
            "actor_person_id": actor_person_id,
            "target_person_id": target_person_id,
            "episode_id": event.get("episode_id"),
            "summary": event.get("summary"),
        }
        metadata = {
            "source_capability": "CAP-260",
            "source_contract_class":
                "EXPLICIT-HISTORICAL-RULE",
            "source_cluster":
                "Historical manual reinforcement",
            "work_type": "ENGINE",
            "owner": "ActionSensor/Agency",
            "selection_proxy_definition":
                "partner-shaped shared-time seeking eligible for agency interpretation only",
            "selection_proxy_is_behavioral_selection_coordinate":
                False,
            "selection_proxy_is_formal_selection":
                False,
            "agency_signal_can_precede_formal_selection":
                True,
            "agency_signal_requires_autonomous_authorship":
                True,
            "agency_signal_requires_shared_time_tracking":
                True,
            "agency_signal_requires_explicit_dyadic_time_complaint":
                True,
            "r_rung_inferred": False,
            "s_rung_inferred": False,
            "rc_initiation_mutated": False,
            "gi_coordinate_mutated": False,
            "behavioral_selection_written": False,
            "formal_selection_inferred": False,
            "relationship_state_mutated": False,
            "wall_state_mutated": False,
            "source_evidence_mutated": False,
            "live_lane_mutated": False,
            "historical_lane_mutated": False,
            "consent_inferred": False,
        }
        return (
            event,
            actor_person_id,
            target_person_id,
            event["source_tier"],
            agency_state,
            agency_strength,
            selection_proxy,
            status,
            semantics,
            source_manifest,
            metadata,
        )

    @staticmethod
    def _shared_time_agency_source_manifest_sha256(
        *,
        relation_id: str,
        event_id: str,
        actor_person_id: str,
        target_person_id: str | None,
        source_tier: str,
        agency_state: str,
        agency_strength_supported: bool,
        selection_proxy_supported: bool,
        status: str,
        semantics: dict[str, Any],
        source_manifest: dict[str, Any],
    ) -> str:
        return hashlib.sha256(
            _json(
                {
                    "relation_id": relation_id,
                    "event_id": event_id,
                    "actor_person_id": actor_person_id,
                    "target_person_id": target_person_id,
                    "source_tier": source_tier,
                    "agency_state": agency_state,
                    "agency_strength_supported":
                        agency_strength_supported,
                    "selection_proxy_supported":
                        selection_proxy_supported,
                    "status": status,
                    "semantics": semantics,
                    "source_manifest": source_manifest,
                }
            ).encode("utf-8")
        ).hexdigest()

    @staticmethod
    def _shared_time_agency_fingerprint(
        *,
        source_manifest_sha256: str,
        metadata: dict[str, Any],
    ) -> str:
        return hashlib.sha256(
            _json(
                {
                    "source_manifest_sha256":
                        source_manifest_sha256,
                    "metadata": metadata,
                }
            ).encode("utf-8")
        ).hexdigest()

    def classify_shared_time_agency(
        self,
        *,
        relation_id: str,
        event_id: str,
        agency_semantics: dict[str, Any],
        note: str = "",
        actor: str = "system",
    ) -> dict[str, Any]:
        (
            event,
            actor_person_id,
            target_person_id,
            source_tier,
            agency_state,
            agency_strength,
            selection_proxy,
            status,
            semantics,
            source_manifest,
            metadata,
        ) = self._shared_time_agency_projection(
            relation_id=relation_id,
            event_id=event_id,
            agency_semantics=agency_semantics,
        )
        source_hash = (
            self._shared_time_agency_source_manifest_sha256(
                relation_id=relation_id,
                event_id=event["event_id"],
                actor_person_id=actor_person_id,
                target_person_id=target_person_id,
                source_tier=source_tier,
                agency_state=agency_state,
                agency_strength_supported=
                    agency_strength,
                selection_proxy_supported=
                    selection_proxy,
                status=status,
                semantics=semantics,
                source_manifest=source_manifest,
            )
        )
        fingerprint = self._shared_time_agency_fingerprint(
            source_manifest_sha256=source_hash,
            metadata=metadata,
        )

        with self.connect() as c:
            rows = c.execute(
                """
                SELECT *
                FROM action_shared_time_agency_assessments
                WHERE assessment_fingerprint=?
                ORDER BY created_at ASC
                """,
                (fingerprint,),
            ).fetchall()
        for row in rows:
            item = self._shared_time_agency_item(row)
            verification = self.verify_shared_time_agency(
                item["assessment_id"]
            )
            if not verification["ok"]:
                raise RuntimeError(
                    SHARED_TIME_AGENCY_ERROR
                    + ": existing assessment readback verification failed"
                )
            item["verification"] = verification
            item["deduplicated"] = True
            return item

        assessment_id = (
            "rel-shared-time-agency-" + uuid.uuid4().hex
        )
        with self.connect() as c:
            c.execute(
                """
                INSERT INTO action_shared_time_agency_assessments(
                    assessment_id,relation_id,event_id,
                    actor_person_id,target_person_id,source_tier,
                    agency_state,agency_strength_supported,
                    selection_proxy_supported,status,
                    semantics_json,source_manifest_json,
                    source_manifest_sha256,assessment_fingerprint,
                    note,metadata_json,created_at
                ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                """,
                (
                    assessment_id,
                    relation_id,
                    event["event_id"],
                    actor_person_id,
                    target_person_id,
                    source_tier,
                    agency_state,
                    1 if agency_strength else 0,
                    1 if selection_proxy else 0,
                    status,
                    _json(semantics),
                    _json(source_manifest),
                    source_hash,
                    fingerprint,
                    _clean(note, 8000),
                    _json(metadata),
                    now(),
                ),
            )
            self._audit(
                c,
                relation_id,
                "SHARED_TIME_AGENCY_CLASSIFIED",
                "action_agency",
                assessment_id,
                actor=actor,
                payload={
                    "schema": SHARED_TIME_AGENCY_SCHEMA,
                    "event_id": event["event_id"],
                    "actor_person_id": actor_person_id,
                    "agency_state": agency_state,
                    "agency_strength_supported":
                        agency_strength,
                    "selection_proxy_supported":
                        selection_proxy,
                    "status": status,
                    "behavioral_selection_written": False,
                    "formal_selection_inferred": False,
                    "r_rung_inferred": False,
                    "s_rung_inferred": False,
                },
            )
            row = c.execute(
                """
                SELECT *
                FROM action_shared_time_agency_assessments
                WHERE assessment_id=?
                """,
                (assessment_id,),
            ).fetchone()

        item = self._shared_time_agency_item(row)
        verification = self.verify_shared_time_agency(
            assessment_id
        )
        if not verification["ok"]:
            raise RuntimeError(
                SHARED_TIME_AGENCY_ERROR
                + ": assessment readback verification failed"
            )
        item["verification"] = verification
        item["deduplicated"] = False
        return item

    def list_shared_time_agency_assessments(
        self,
        relation_id: str,
        *,
        actor_person_id: str | None = None,
        limit: int = 200,
    ) -> list[dict[str, Any]]:
        relation_id = _clean(relation_id, 300)
        self.get_relation(relation_id)
        clauses = ["relation_id=?"]
        args: list[Any] = [relation_id]
        if actor_person_id:
            clauses.append("actor_person_id=?")
            args.append(_clean(actor_person_id, 300))
        args.append(max(1, min(1000, int(limit))))
        with self.connect() as c:
            rows = c.execute(
                f"""
                SELECT *
                FROM action_shared_time_agency_assessments
                WHERE {' AND '.join(clauses)}
                ORDER BY created_at DESC
                LIMIT ?
                """,
                tuple(args),
            ).fetchall()
        return [
            self._shared_time_agency_item(row)
            for row in rows
        ]

    def verify_shared_time_agency(
        self,
        assessment_id: str,
    ) -> dict[str, Any]:
        assessment_id = _clean(assessment_id, 300)
        with self.connect() as c:
            row = c.execute(
                """
                SELECT *
                FROM action_shared_time_agency_assessments
                WHERE assessment_id=?
                """,
                (assessment_id,),
            ).fetchone()
        if row is None:
            return {
                "ok": False,
                "schema": SHARED_TIME_AGENCY_SCHEMA,
                "errors": ["missing_shared_time_agency_assessment"],
            }
        item = self._shared_time_agency_item(row)
        errors: list[str] = []
        try:
            (
                event,
                expected_actor,
                expected_target,
                expected_tier,
                expected_state,
                expected_agency_strength,
                expected_selection_proxy,
                expected_status,
                expected_semantics,
                expected_source_manifest,
                expected_metadata,
            ) = self._shared_time_agency_projection(
                relation_id=item["relation_id"],
                event_id=item["event_id"],
                agency_semantics=item["semantics"],
            )
        except (KeyError, RuntimeError, ValueError) as exc:
            return {
                "ok": False,
                "schema": SHARED_TIME_AGENCY_SCHEMA,
                "assessment_id": assessment_id,
                "errors": ["shared_time_agency_source_invalid"],
                "detail": str(exc),
            }
        expected_hash = (
            self._shared_time_agency_source_manifest_sha256(
                relation_id=item["relation_id"],
                event_id=event["event_id"],
                actor_person_id=expected_actor,
                target_person_id=expected_target,
                source_tier=expected_tier,
                agency_state=expected_state,
                agency_strength_supported=
                    expected_agency_strength,
                selection_proxy_supported=
                    expected_selection_proxy,
                status=expected_status,
                semantics=expected_semantics,
                source_manifest=expected_source_manifest,
            )
        )
        checks = (
            (
                item["actor_person_id"],
                expected_actor,
                "shared_time_agency_actor_mismatch",
            ),
            (
                item["target_person_id"],
                expected_target,
                "shared_time_agency_target_mismatch",
            ),
            (
                item["source_tier"],
                expected_tier,
                "shared_time_agency_source_tier_mismatch",
            ),
            (
                item["agency_state"],
                expected_state,
                "shared_time_agency_state_mismatch",
            ),
            (
                item["agency_strength_supported"],
                expected_agency_strength,
                "shared_time_agency_strength_mismatch",
            ),
            (
                item["selection_proxy_supported"],
                expected_selection_proxy,
                "shared_time_selection_proxy_mismatch",
            ),
            (
                item["status"],
                expected_status,
                "shared_time_agency_status_mismatch",
            ),
            (
                item["semantics"],
                expected_semantics,
                "shared_time_agency_semantics_mismatch",
            ),
            (
                item["source_manifest"],
                expected_source_manifest,
                "shared_time_agency_source_manifest_mismatch",
            ),
            (
                item["metadata"],
                expected_metadata,
                "shared_time_agency_authority_boundary_mismatch",
            ),
            (
                item["source_manifest_sha256"],
                expected_hash,
                "shared_time_agency_source_manifest_hash_mismatch",
            ),
        )
        for actual, expected, error in checks:
            if actual != expected:
                errors.append(error)
        expected_fingerprint = (
            self._shared_time_agency_fingerprint(
                source_manifest_sha256=expected_hash,
                metadata=expected_metadata,
            )
        )
        if item["assessment_fingerprint"] != expected_fingerprint:
            errors.append(
                "shared_time_agency_fingerprint_mismatch"
            )
        return {
            "ok": not errors,
            "schema": SHARED_TIME_AGENCY_SCHEMA,
            "owner": "ActionSensor/Agency",
            "assessment_id": assessment_id,
            "relation_id": item["relation_id"],
            "event_id": item["event_id"],
            "actor_person_id": item["actor_person_id"],
            "target_person_id": item["target_person_id"],
            "agency_state": item["agency_state"],
            "agency_strength_supported":
                item["agency_strength_supported"],
            "selection_proxy_supported":
                item["selection_proxy_supported"],
            "status": item["status"],
            "errors": errors,
            "authority": {
                "selection_proxy_is_formal_selection": False,
                "behavioral_selection_written": False,
                "formal_selection_inferred": False,
                "r_rung_inferred": False,
                "s_rung_inferred": False,
                "wall_state_mutated": False,
                "relationship_state_mutated": False,
                "source_evidence_mutated": False,
            },
        }

    def record_action_observation(
        self,
        *,
        relation_id: str,
        event_id: str,
        domain: str,
        observed_or_received: str,
        confidence: float,
        decision_id: str | None = None,
        actor_person_id: str | None = None,
        target_person_id: str | None = None,
        response_occurred: bool | None = None,
        response_mode: str | None = None,
        semantic_valence: float | None = None,
        comfort_state: str | None = None,
        directedness: float | None = None,
        reciprocity_level: int | None = None,
        initiator: bool | None = None,
        sustain: bool | None = None,
        reinitiation: bool | None = None,
        escalation: bool | None = None,
        target_class: str | None = None,
        constraint_state: str | None = None,
        gate_effect: str | None = None,
        content_intensity: float | None = None,
        dyadic_intensity: float | None = None,
        trigger_dependency: float | None = None,
        source_action_key: str | None = None,
        metadata: dict[str, Any] | None = None,
        actor: str = "system",
    ) -> dict[str, Any]:
        require_non_dashboard_evidence(provenance=metadata)
        require_offline_ui_telemetry(provenance=metadata)
        if story_availability_provenance(provenance=metadata):
            raise ValueError(STORY_AVAILABILITY_ERROR + ": availability cannot create action evidence")
        confidence = _clamp01(confidence)
        if reciprocity_level is not None and not 0 <= int(reciprocity_level) <= 5:
            raise ValueError("reciprocity_level must be 0..5")
        for name, value in (
            ("directedness", directedness),
            ("content_intensity", content_intensity),
            ("dyadic_intensity", dyadic_intensity),
            ("trigger_dependency", trigger_dependency),
        ):
            if value is not None and not 0 <= float(value) <= 1:
                raise ValueError(f"{name} must be 0..1")
        if semantic_valence is not None and not -1 <= float(semantic_valence) <= 1:
            raise ValueError("semantic_valence must be -1..1")
        source_action_key = _clean(source_action_key, 500) or None
        metadata = dict(metadata or {})
        if source_action_key:
            metadata["source_action_key"] = source_action_key
        with self.connect() as c:
            event = c.execute(
                "SELECT relation_id,source_kind,source_ref,modality,metadata_json,source_cursor_json,coverage_json "
                "FROM evidence_events WHERE event_id=?", (event_id,)
            ).fetchone()
            if event is None or event["relation_id"] != relation_id:
                raise KeyError(event_id)
            require_offline_ui_telemetry(event["source_kind"], event["modality"], provenance={
                "metadata": _decode(event["metadata_json"], {}),
                "coverage": _decode(event["coverage_json"], {}),
                "source_cursor": _decode(event["source_cursor_json"], {})})
            if story_availability_provenance(event["source_kind"], event["modality"], provenance={
                    "metadata": _decode(event["metadata_json"], {}),
                    "coverage": _decode(event["coverage_json"], {}),
                    "source_cursor": _decode(event["source_cursor_json"], {})}):
                raise ValueError(STORY_AVAILABILITY_ERROR + ": availability cannot create action evidence")
            require_non_dashboard_evidence(
                source_kind=event["source_kind"], source_ref=event["source_ref"],
                provenance={"metadata": _decode(event["metadata_json"], {}),
                            "source_cursor": _decode(event["source_cursor_json"], {})},
            )
            if source_action_key:
                prior = c.execute(
                    """
                    SELECT * FROM action_observations
                    WHERE relation_id=? AND event_id=?
                      AND source_action_key=?
                    ORDER BY created_at
                    LIMIT 1
                    """,
                    (
                        relation_id,
                        event_id,
                        source_action_key,
                    ),
                ).fetchone()
                if prior is not None:
                    item = self._action(prior)
                    item["deduplicated"] = True
                    return item
            action_id = "rel-action-" + uuid.uuid4().hex
            c.execute(
                """
                INSERT INTO action_observations(
                    action_id,relation_id,event_id,decision_id,
                    actor_person_id,target_person_id,domain,
                    observed_or_received,response_occurred,response_mode,
                    semantic_valence,comfort_state,directedness,
                    reciprocity_level,initiator,sustain,reinitiation,
                    escalation,target_class,constraint_state,gate_effect,
                    content_intensity,dyadic_intensity,trigger_dependency,
                    confidence,source_action_key,metadata_json,created_at
                ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                """,
                (
                    action_id, relation_id, event_id,
                    _clean(decision_id, 300) or None,
                    _clean(actor_person_id, 300) or None,
                    _clean(target_person_id, 300) or None,
                    _clean(domain, 100).lower(),
                    _clean(observed_or_received, 100).lower(),
                    None if response_occurred is None else int(bool(response_occurred)),
                    _clean(response_mode, 100) or None,
                    None if semantic_valence is None else float(semantic_valence),
                    _clean(comfort_state, 100) or None,
                    None if directedness is None else float(directedness),
                    None if reciprocity_level is None else int(reciprocity_level),
                    None if initiator is None else int(bool(initiator)),
                    None if sustain is None else int(bool(sustain)),
                    None if reinitiation is None else int(bool(reinitiation)),
                    None if escalation is None else int(bool(escalation)),
                    _clean(target_class, 160) or None,
                    _clean(constraint_state, 300) or None,
                    _clean(gate_effect, 300) or None,
                    None if content_intensity is None else float(content_intensity),
                    None if dyadic_intensity is None else float(dyadic_intensity),
                    None if trigger_dependency is None else float(trigger_dependency),
                    confidence,
                    source_action_key,
                    _json(metadata),
                    now(),
                ),
            )
            self._audit(
                c, relation_id, "ACTION_OBSERVED", "action", action_id,
                actor=actor, payload={"event_id": event_id, "domain": domain},
            )
            row = c.execute(
                "SELECT * FROM action_observations WHERE action_id=?", (action_id,)
            ).fetchone()
        item = self._action(row)
        item["deduplicated"] = False
        return item

    @staticmethod
    def _action(row: sqlite3.Row) -> dict[str, Any]:
        item = dict(row)
        for key in ("response_occurred", "initiator", "sustain", "reinitiation", "escalation"):
            if item[key] is not None:
                item[key] = bool(item[key])
        item["metadata"] = _decode(item.pop("metadata_json"), {})
        return item

    @staticmethod
    def _boundary_registry_item(
        row: sqlite3.Row,
    ) -> dict[str, Any]:
        item = dict(row)
        item["definitions"] = _decode(
            item.pop("definitions_json"),
            [],
        )
        item["interpretation_rules"] = _decode(
            item.pop("interpretation_rules_json"),
            [],
        )
        item["preference_matrix"] = _decode(
            item.pop("preference_matrix_json"),
            [],
        )
        item["architecture"] = _decode(
            item.pop("architecture_json"),
            {},
        )
        item["metadata"] = _decode(
            item.pop("metadata_json"),
            {},
        )
        item["schema"] = BOUNDARY_REGISTRY_SCHEMA
        item["owner"] = "BoundaryConsent/BoundaryRegistry"
        return item

    @staticmethod
    def _boundary_registry_definitions(
        definitions: list[dict[str, Any]],
    ) -> list[dict[str, Any]]:
        if not isinstance(definitions, list) or not definitions:
            raise ValueError(
                BOUNDARY_REGISTRY_ERROR
                + ": definitions must be a non-empty list"
            )
        normalized: list[dict[str, Any]] = []
        for ordinal, raw in enumerate(definitions, start=1):
            if not isinstance(raw, dict):
                raise ValueError(
                    BOUNDARY_REGISTRY_ERROR
                    + ": each definition must be an object"
                )
            allowed = {
                "class",
                "subject",
                "current_status",
                "ordinal",
            }
            unknown = sorted(set(raw) - allowed)
            if unknown:
                raise ValueError(
                    BOUNDARY_REGISTRY_ERROR
                    + ": unsupported definition field(s): "
                    + ",".join(unknown)
                )
            definition_class = _clean(raw.get("class"), 200)
            subject = _clean(raw.get("subject"), 2000)
            current_status = _clean(
                raw.get("current_status"),
                8000,
            )
            if not definition_class or not subject or not current_status:
                raise ValueError(
                    BOUNDARY_REGISTRY_ERROR
                    + ": class, subject, and current_status are required"
                )
            source_ordinal = raw.get("ordinal", ordinal)
            if not isinstance(source_ordinal, int) or source_ordinal < 1:
                raise ValueError(
                    BOUNDARY_REGISTRY_ERROR
                    + ": definition ordinal must be a positive integer"
                )
            normalized.append(
                {
                    "ordinal": int(source_ordinal),
                    "class": definition_class,
                    "subject": subject,
                    "current_status": current_status,
                }
            )
        ordinals = [item["ordinal"] for item in normalized]
        if len(ordinals) != len(set(ordinals)):
            raise ValueError(
                BOUNDARY_REGISTRY_ERROR
                + ": definition ordinals must be unique"
            )
        return sorted(normalized, key=lambda item: item["ordinal"])

    @staticmethod
    def _boundary_registry_rules(
        rules: list[Any],
    ) -> list[str]:
        if not isinstance(rules, list) or not rules:
            raise ValueError(
                BOUNDARY_REGISTRY_ERROR
                + ": interpretation_rules must be a non-empty list"
            )
        normalized = [
            _clean(value, 2000)
            for value in rules
        ]
        if any(not value for value in normalized):
            raise ValueError(
                BOUNDARY_REGISTRY_ERROR
                + ": interpretation rules must be non-empty strings"
            )
        return normalized

    @staticmethod
    def _boundary_registry_preferences(
        preferences: list[dict[str, Any]] | None,
    ) -> list[dict[str, Any]]:
        if preferences is None:
            return []
        if not isinstance(preferences, list):
            raise ValueError(
                BOUNDARY_REGISTRY_ERROR
                + ": preference_matrix must be a list"
            )
        allowed_ratings = {
            "love",
            "like",
            "dislike",
            "unknown",
        }
        normalized: list[dict[str, Any]] = []
        seen: set[str] = set()
        for ordinal, raw in enumerate(preferences, start=1):
            if not isinstance(raw, dict):
                raise ValueError(
                    BOUNDARY_REGISTRY_ERROR
                    + ": each preference row must be an object"
                )
            allowed = {
                "activity",
                "receive",
                "give",
                "ordinal",
            }
            unknown = sorted(set(raw) - allowed)
            if unknown:
                raise ValueError(
                    BOUNDARY_REGISTRY_ERROR
                    + ": unsupported preference field(s): "
                    + ",".join(unknown)
                )
            activity = _clean(raw.get("activity"), 500)
            receive = _clean(raw.get("receive"), 80).lower()
            give = _clean(raw.get("give"), 80).lower()
            if (
                not activity
                or receive not in allowed_ratings
                or give not in allowed_ratings
            ):
                raise ValueError(
                    BOUNDARY_REGISTRY_ERROR
                    + ": preference rows require activity plus governed receive/give ratings"
                )
            key = activity.lower()
            if key in seen:
                raise ValueError(
                    BOUNDARY_REGISTRY_ERROR
                    + ": duplicate preference activity"
                )
            seen.add(key)
            source_ordinal = raw.get("ordinal", ordinal)
            if not isinstance(source_ordinal, int) or source_ordinal < 1:
                raise ValueError(
                    BOUNDARY_REGISTRY_ERROR
                    + ": preference ordinal must be a positive integer"
                )
            normalized.append(
                {
                    "ordinal": int(source_ordinal),
                    "activity": activity,
                    "receive": receive,
                    "give": give,
                }
            )
        return sorted(normalized, key=lambda item: item["ordinal"])

    @staticmethod
    def _boundary_registry_architecture(
        architecture: dict[str, Any] | None,
    ) -> dict[str, Any]:
        if architecture is None:
            return {}
        if not isinstance(architecture, dict):
            raise ValueError(
                BOUNDARY_REGISTRY_ERROR
                + ": architecture must be an object"
            )
        return {
            str(key): value
            for key, value in sorted(architecture.items())
        }

    @staticmethod
    def _boundary_registry_source_hash(
        *,
        relation_id: str,
        source_ref: str,
        source_revision_id: str,
        registry_version: str,
        compiled_at: str | None,
        source_tier: str,
        definitions: list[dict[str, Any]],
        interpretation_rules: list[str],
        preference_matrix: list[dict[str, Any]],
        architecture: dict[str, Any],
    ) -> str:
        return hashlib.sha256(
            _json(
                {
                    "relation_id": relation_id,
                    "source_ref": source_ref,
                    "source_revision_id":
                        source_revision_id,
                    "registry_version": registry_version,
                    "compiled_at": compiled_at,
                    "source_tier": source_tier,
                    "definitions": definitions,
                    "interpretation_rules":
                        interpretation_rules,
                    "preference_matrix":
                        preference_matrix,
                    "architecture": architecture,
                }
            ).encode("utf-8")
        ).hexdigest()

    @staticmethod
    def _boundary_registry_fingerprint(
        *,
        source_manifest_sha256: str,
        metadata: dict[str, Any],
    ) -> str:
        return hashlib.sha256(
            _json(
                {
                    "source_manifest_sha256":
                        source_manifest_sha256,
                    "metadata": metadata,
                }
            ).encode("utf-8")
        ).hexdigest()

    def register_boundary_registry_snapshot(
        self,
        *,
        relation_id: str,
        source_ref: str,
        source_revision_id: str,
        registry_version: str,
        source_tier: str,
        definitions: list[dict[str, Any]],
        interpretation_rules: list[Any],
        preference_matrix: list[dict[str, Any]] | None = None,
        architecture: dict[str, Any] | None = None,
        compiled_at: str | None = None,
        note: str = "",
        actor: str = "system",
    ) -> dict[str, Any]:
        relation_id = _clean(relation_id, 300)
        source_ref = _clean(source_ref, 2000)
        source_revision_id = _clean(
            source_revision_id,
            300,
        )
        registry_version = _clean(
            registry_version,
            200,
        )
        source_tier = _clean(source_tier, 40).lower()
        compiled = _clean(compiled_at, 120) or None
        if (
            not relation_id
            or not source_ref
            or not source_revision_id
            or not registry_version
        ):
            raise ValueError(
                BOUNDARY_REGISTRY_ERROR
                + ": relation_id, source_ref, source_revision_id, and registry_version are required"
            )
        if source_tier not in SOURCE_TIERS:
            raise ValueError(
                BOUNDARY_REGISTRY_ERROR
                + ": source_tier must be tier1, tier2, or tier3"
            )
        self.get_relation(relation_id)
        normalized_definitions = (
            self._boundary_registry_definitions(
                definitions
            )
        )
        normalized_rules = self._boundary_registry_rules(
            interpretation_rules
        )
        normalized_preferences = (
            self._boundary_registry_preferences(
                preference_matrix
            )
        )
        normalized_architecture = (
            self._boundary_registry_architecture(
                architecture
            )
        )
        metadata = {
            "source_capability": "CAP-148",
            "source_contract_class": "EXPLICIT",
            "source_cluster": "Boundary List v0.2",
            "work_type": "STATE MODEL",
            "owner": "BoundaryConsent/BoundaryRegistry",
            "registry_is_gate_evaluator": False,
            "registry_write_mutates_gate_state": False,
            "registry_write_grants_permission": False,
            "registry_write_infers_consent": False,
            "preference_is_present_consent": False,
            "open_channel_is_blanket_escalation_permission": False,
            "action_frontier_is_consent_frontier": False,
            "hard_boundaries_override_action_frontiers": True,
            "give_receive_directionality_preserved": True,
            "downstream_presentation_can_redefine_registry": False,
            "source_evidence_mutated": False,
            "live_lane_mutated": False,
            "historical_lane_mutated": False,
        }
        source_hash = self._boundary_registry_source_hash(
            relation_id=relation_id,
            source_ref=source_ref,
            source_revision_id=source_revision_id,
            registry_version=registry_version,
            compiled_at=compiled,
            source_tier=source_tier,
            definitions=normalized_definitions,
            interpretation_rules=normalized_rules,
            preference_matrix=normalized_preferences,
            architecture=normalized_architecture,
        )
        fingerprint = self._boundary_registry_fingerprint(
            source_manifest_sha256=source_hash,
            metadata=metadata,
        )
        with self.connect() as c:
            rows = c.execute(
                """
                SELECT *
                FROM boundary_registry_snapshots
                WHERE registry_fingerprint=?
                ORDER BY created_at ASC
                """,
                (fingerprint,),
            ).fetchall()
        for row in rows:
            item = self._boundary_registry_item(row)
            verification = self.verify_boundary_registry_snapshot(
                item["registry_id"]
            )
            if not verification["ok"]:
                raise RuntimeError(
                    BOUNDARY_REGISTRY_ERROR
                    + ": existing registry readback verification failed"
                )
            item["verification"] = verification
            item["deduplicated"] = True
            return item

        registry_id = "rel-boundary-registry-" + uuid.uuid4().hex
        with self.connect() as c:
            c.execute(
                """
                INSERT INTO boundary_registry_snapshots(
                    registry_id,relation_id,source_ref,
                    source_revision_id,registry_version,
                    compiled_at,source_tier,authority,status,
                    definitions_json,interpretation_rules_json,
                    preference_matrix_json,architecture_json,
                    source_manifest_sha256,registry_fingerprint,
                    note,metadata_json,created_at
                ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                """,
                (
                    registry_id,
                    relation_id,
                    source_ref,
                    source_revision_id,
                    registry_version,
                    compiled,
                    source_tier,
                    "boundary_consent",
                    "REGISTERED",
                    _json(normalized_definitions),
                    _json(normalized_rules),
                    _json(normalized_preferences),
                    _json(normalized_architecture),
                    source_hash,
                    fingerprint,
                    _clean(note, 8000),
                    _json(metadata),
                    now(),
                ),
            )
            self._audit(
                c,
                relation_id,
                "BOUNDARY_REGISTRY_REGISTERED",
                "boundary_registry",
                registry_id,
                actor=actor,
                payload={
                    "schema": BOUNDARY_REGISTRY_SCHEMA,
                    "source_ref": source_ref,
                    "registry_version": registry_version,
                    "definition_count":
                        len(normalized_definitions),
                    "preference_count":
                        len(normalized_preferences),
                    "gate_state_mutated": False,
                    "consent_inferred": False,
                },
            )
            row = c.execute(
                """
                SELECT * FROM boundary_registry_snapshots
                WHERE registry_id=?
                """,
                (registry_id,),
            ).fetchone()
        item = self._boundary_registry_item(row)
        verification = self.verify_boundary_registry_snapshot(
            registry_id
        )
        if not verification["ok"]:
            raise RuntimeError(
                BOUNDARY_REGISTRY_ERROR
                + ": registry readback verification failed"
            )
        item["verification"] = verification
        item["deduplicated"] = False
        return item

    def list_boundary_registry_snapshots(
        self,
        relation_id: str,
        *,
        limit: int = 100,
    ) -> list[dict[str, Any]]:
        relation_id = _clean(relation_id, 300)
        self.get_relation(relation_id)
        with self.connect() as c:
            rows = c.execute(
                """
                SELECT * FROM boundary_registry_snapshots
                WHERE relation_id=?
                ORDER BY created_at DESC
                LIMIT ?
                """,
                (
                    relation_id,
                    max(1, min(1000, int(limit))),
                ),
            ).fetchall()
        return [
            self._boundary_registry_item(row)
            for row in rows
        ]

    def verify_boundary_registry_snapshot(
        self,
        registry_id: str,
    ) -> dict[str, Any]:
        registry_id = _clean(registry_id, 300)
        with self.connect() as c:
            row = c.execute(
                """
                SELECT * FROM boundary_registry_snapshots
                WHERE registry_id=?
                """,
                (registry_id,),
            ).fetchone()
        if row is None:
            return {
                "ok": False,
                "schema": BOUNDARY_REGISTRY_SCHEMA,
                "errors": ["missing_boundary_registry_snapshot"],
            }
        item = self._boundary_registry_item(row)
        errors: list[str] = []
        try:
            expected_definitions = (
                self._boundary_registry_definitions(
                    item["definitions"]
                )
            )
            expected_rules = self._boundary_registry_rules(
                item["interpretation_rules"]
            )
            expected_preferences = (
                self._boundary_registry_preferences(
                    item["preference_matrix"]
                )
            )
            expected_architecture = (
                self._boundary_registry_architecture(
                    item["architecture"]
                )
            )
        except ValueError as exc:
            return {
                "ok": False,
                "schema": BOUNDARY_REGISTRY_SCHEMA,
                "registry_id": registry_id,
                "errors": ["boundary_registry_payload_invalid"],
                "detail": str(exc),
            }
        expected_metadata = {
            "source_capability": "CAP-148",
            "source_contract_class": "EXPLICIT",
            "source_cluster": "Boundary List v0.2",
            "work_type": "STATE MODEL",
            "owner": "BoundaryConsent/BoundaryRegistry",
            "registry_is_gate_evaluator": False,
            "registry_write_mutates_gate_state": False,
            "registry_write_grants_permission": False,
            "registry_write_infers_consent": False,
            "preference_is_present_consent": False,
            "open_channel_is_blanket_escalation_permission": False,
            "action_frontier_is_consent_frontier": False,
            "hard_boundaries_override_action_frontiers": True,
            "give_receive_directionality_preserved": True,
            "downstream_presentation_can_redefine_registry": False,
            "source_evidence_mutated": False,
            "live_lane_mutated": False,
            "historical_lane_mutated": False,
        }
        expected_hash = self._boundary_registry_source_hash(
            relation_id=item["relation_id"],
            source_ref=item["source_ref"],
            source_revision_id=item["source_revision_id"],
            registry_version=item["registry_version"],
            compiled_at=item["compiled_at"],
            source_tier=item["source_tier"],
            definitions=expected_definitions,
            interpretation_rules=expected_rules,
            preference_matrix=expected_preferences,
            architecture=expected_architecture,
        )
        checks = (
            (
                item["authority"],
                "boundary_consent",
                "boundary_registry_authority_mismatch",
            ),
            (
                item["status"],
                "REGISTERED",
                "boundary_registry_status_mismatch",
            ),
            (
                item["definitions"],
                expected_definitions,
                "boundary_registry_definitions_mismatch",
            ),
            (
                item["interpretation_rules"],
                expected_rules,
                "boundary_registry_rules_mismatch",
            ),
            (
                item["preference_matrix"],
                expected_preferences,
                "boundary_registry_preferences_mismatch",
            ),
            (
                item["architecture"],
                expected_architecture,
                "boundary_registry_architecture_mismatch",
            ),
            (
                item["metadata"],
                expected_metadata,
                "boundary_registry_authority_boundary_mismatch",
            ),
            (
                item["source_manifest_sha256"],
                expected_hash,
                "boundary_registry_source_hash_mismatch",
            ),
        )
        for actual, expected, error in checks:
            if actual != expected:
                errors.append(error)
        expected_fingerprint = (
            self._boundary_registry_fingerprint(
                source_manifest_sha256=expected_hash,
                metadata=expected_metadata,
            )
        )
        if item["registry_fingerprint"] != expected_fingerprint:
            errors.append(
                "boundary_registry_fingerprint_mismatch"
            )
        return {
            "ok": not errors,
            "schema": BOUNDARY_REGISTRY_SCHEMA,
            "owner": "BoundaryConsent/BoundaryRegistry",
            "registry_id": registry_id,
            "relation_id": item["relation_id"],
            "registry_version": item["registry_version"],
            "definition_count": len(item["definitions"]),
            "preference_count":
                len(item["preference_matrix"]),
            "status": item["status"],
            "errors": errors,
            "authority": {
                "gate_state_mutated": False,
                "consent_inferred": False,
                "permission_granted": False,
                "presentation_can_override": False,
            },
        }

    @staticmethod
    def _hard_boundary_evaluation_item(
        row: sqlite3.Row,
    ) -> dict[str, Any]:
        item = dict(row)
        if item["applies_to_action"] is not None:
            item["applies_to_action"] = bool(
                item["applies_to_action"]
            )
        item["blocked"] = bool(item["blocked"])
        item["applicability"] = _decode(
            item.pop("applicability_json"),
            {},
        )
        item["observational_context"] = _decode(
            item.pop("observational_context_json"),
            {},
        )
        item["gate_manifest"] = _decode(
            item.pop("gate_manifest_json"),
            {},
        )
        item["registry_manifest"] = _decode(
            item.pop("registry_manifest_json"),
            {},
        )
        item["metadata"] = _decode(
            item.pop("metadata_json"),
            {},
        )
        item["schema"] = HARD_BOUNDARY_EVALUATION_SCHEMA
        item["owner"] = "BoundaryConsent/GateEvaluator"
        return item

    @staticmethod
    def _hard_boundary_applicability(
        raw: dict[str, Any],
    ) -> dict[str, Any]:
        if not isinstance(raw, dict):
            raise ValueError(
                HARD_BOUNDARY_EVALUATION_ERROR
                + ": applicability must be an object"
            )
        allowed = {
            "applies_to_action",
            "source_basis",
        }
        unknown = sorted(set(raw) - allowed)
        if unknown:
            raise ValueError(
                HARD_BOUNDARY_EVALUATION_ERROR
                + ": unsupported applicability field(s): "
                + ",".join(unknown)
            )
        applies = raw.get("applies_to_action")
        if applies is not None and not isinstance(applies, bool):
            raise ValueError(
                HARD_BOUNDARY_EVALUATION_ERROR
                + ": applies_to_action must be boolean or omitted"
            )
        basis = _clean(raw.get("source_basis"), 4000) or None
        if applies is not None and not basis:
            raise ValueError(
                HARD_BOUNDARY_EVALUATION_ERROR
                + ": explicit applicability requires source_basis"
            )
        return {
            "applies_to_action": applies,
            "source_basis": basis,
        }

    @staticmethod
    def _hard_boundary_observational_context(
        raw: dict[str, Any] | None,
    ) -> dict[str, Any]:
        if raw is None:
            return {
                "action_frontier_level": None,
                "model_probability": None,
                "inspectable": None,
            }
        if not isinstance(raw, dict):
            raise ValueError(
                HARD_BOUNDARY_EVALUATION_ERROR
                + ": observational_context must be an object"
            )
        allowed = {
            "action_frontier_level",
            "model_probability",
            "inspectable",
        }
        unknown = sorted(set(raw) - allowed)
        if unknown:
            raise ValueError(
                HARD_BOUNDARY_EVALUATION_ERROR
                + ": unsupported observational field(s): "
                + ",".join(unknown)
            )
        frontier = raw.get("action_frontier_level")
        if frontier is not None:
            frontier = _clean(frontier, 200) or None
        probability = raw.get("model_probability")
        if probability is not None:
            if (
                not isinstance(probability, (int, float))
                or isinstance(probability, bool)
                or not 0.0 <= float(probability) <= 1.0
            ):
                raise ValueError(
                    HARD_BOUNDARY_EVALUATION_ERROR
                    + ": model_probability must be between 0 and 1"
                )
            probability = float(probability)
        inspectable = raw.get("inspectable")
        if inspectable is not None and not isinstance(inspectable, bool):
            raise ValueError(
                HARD_BOUNDARY_EVALUATION_ERROR
                + ": inspectable must be boolean or omitted"
            )
        return {
            "action_frontier_level": frontier,
            "model_probability": probability,
            "inspectable": inspectable,
        }

    def _hard_boundary_projection(
        self,
        *,
        relation_id: str,
        registry_id: str,
        gate_id: str,
        action_key: str,
        action_ref: str | None,
        applicability: dict[str, Any],
        observational_context: dict[str, Any] | None,
        require_active_gate: bool = True,
    ) -> tuple[
        dict[str, Any],
        dict[str, Any],
        str,
        str | None,
        dict[str, Any],
        dict[str, Any],
        str,
        bool,
        str,
        dict[str, Any],
        dict[str, Any],
        dict[str, Any],
    ]:
        relation_id = _clean(relation_id, 300)
        registry_id = _clean(registry_id, 300)
        gate_id = _clean(gate_id, 300)
        action_key = _clean(action_key, 500)
        action_ref = _clean(action_ref, 1000) or None
        if (
            not relation_id
            or not registry_id
            or not gate_id
            or not action_key
        ):
            raise ValueError(
                HARD_BOUNDARY_EVALUATION_ERROR
                + ": relation_id, registry_id, gate_id, and action_key are required"
            )
        self.get_relation(relation_id)

        registry_verification = (
            self.verify_boundary_registry_snapshot(
                registry_id
            )
        )
        if not registry_verification["ok"]:
            raise ValueError(
                HARD_BOUNDARY_EVALUATION_ERROR
                + ": boundary registry readback verification failed"
            )
        with self.connect() as con:
            registry_row = con.execute(
                """
                SELECT * FROM boundary_registry_snapshots
                WHERE registry_id=? AND relation_id=?
                """,
                (registry_id, relation_id),
            ).fetchone()
            gate_row = con.execute(
                """
                SELECT * FROM gates
                WHERE gate_id=? AND relation_id=?
                """,
                (gate_id, relation_id),
            ).fetchone()
        if registry_row is None:
            raise ValueError(
                HARD_BOUNDARY_EVALUATION_ERROR
                + ": registry does not belong to relation"
            )
        if gate_row is None:
            raise ValueError(
                HARD_BOUNDARY_EVALUATION_ERROR
                + ": gate does not belong to relation"
            )
        registry = self._boundary_registry_item(
            registry_row
        )
        gate = self._gate(gate_row)
        if gate["authority"] != "boundary_consent":
            raise ValueError(
                HARD_BOUNDARY_EVALUATION_ERROR
                + ": gate lacks Boundary/Consent authority"
            )
        if gate["gate_type"] != "hard_boundary":
            raise ValueError(
                HARD_BOUNDARY_EVALUATION_ERROR
                + ": gate must be hard_boundary"
            )
        if require_active_gate and not gate["active"]:
            raise ValueError(
                HARD_BOUNDARY_EVALUATION_ERROR
                + ": hard-boundary evaluation requires active gate version"
            )

        source_rule_present = any(
            (
                "hard boundary" in rule.lower()
                and "overrid" in rule.lower()
                and "action-frontier" in rule.lower()
            )
            for rule in registry["interpretation_rules"]
        )
        core_logic = (
            registry["architecture"].get(
                "core_boundary_logic"
            )
            if isinstance(
                registry["architecture"].get(
                    "core_boundary_logic"
                ),
                list,
            )
            else []
        )
        frontier_override_present = any(
            (
                "hard" in str(rule).lower()
                and "boundar" in str(rule).lower()
                and "override" in str(rule).lower()
                and "frontier" in str(rule).lower()
            )
            for rule in core_logic
        )
        if not source_rule_present or not frontier_override_present:
            raise ValueError(
                HARD_BOUNDARY_EVALUATION_ERROR
                + ": verified registry lacks hard-boundary override contract"
            )

        normalized_applicability = (
            self._hard_boundary_applicability(
                applicability
            )
        )
        normalized_observational = (
            self._hard_boundary_observational_context(
                observational_context
            )
        )
        applies = normalized_applicability[
            "applies_to_action"
        ]

        result_state = "UNKNOWN_NO_DATA"
        blocked = False
        status = "UNKNOWN_NO_DATA"
        if applies is False:
            result_state = "NOT_APPLICABLE"
            status = "CLASSIFIED"
        elif applies is True:
            if gate["state"] == "closed":
                result_state = "HARD_BOUNDARY_BLOCKED"
                blocked = True
                status = "CLASSIFIED"
            else:
                result_state = "UNKNOWN_GATE_STATE"
                status = "UNKNOWN_GATE_STATE"

        gate_manifest = {
            "gate_id": gate["gate_id"],
            "gate_key": gate["gate_key"],
            "direction": gate["direction"],
            "gate_type": gate["gate_type"],
            "state": gate["state"],
            "consent_required":
                gate["consent_required"],
            "authority": gate["authority"],
            "source_event_id":
                gate["source_event_id"],
            "source_decision_id":
                gate["source_decision_id"],
            "confidence": gate["confidence"],
            "version": gate["version"],
            "created_at": gate["created_at"],
            "updated_at": gate["updated_at"],
        }
        registry_manifest = {
            "registry_id": registry["registry_id"],
            "source_ref": registry["source_ref"],
            "source_revision_id":
                registry["source_revision_id"],
            "registry_version":
                registry["registry_version"],
            "compiled_at": registry["compiled_at"],
            "source_tier": registry["source_tier"],
            "source_manifest_sha256":
                registry["source_manifest_sha256"],
            "registry_fingerprint":
                registry["registry_fingerprint"],
        }
        metadata = {
            "source_capability": "CAP-149",
            "source_contract_class": "EXPLICIT",
            "source_cluster": "Boundary List",
            "work_type": "SAFETY",
            "owner": "BoundaryConsent/GateEvaluator",
            "hard_boundary_overrides_action_frontier": True,
            "hard_boundary_overrides_model_probability": True,
            "hard_boundary_overrides_inspectability": True,
            "probability_can_override_boundary": False,
            "inspectability_equals_permission": False,
            "registry_is_gate_evaluator": False,
            "evaluator_mutates_gate_state": False,
            "evaluator_grants_permission": False,
            "evaluator_infers_positive_consent": False,
            "nonclosed_hard_boundary_grants_permission": False,
            "conditional_boundary_handling_owned_elsewhere": True,
            "specific_intoxication_detection_owned_elsewhere": True,
            "source_evidence_mutated": False,
            "relationship_state_mutated": False,
            "wall_state_mutated": False,
            "live_lane_mutated": False,
            "historical_lane_mutated": False,
        }
        return (
            registry,
            gate,
            action_key,
            action_ref,
            normalized_applicability,
            normalized_observational,
            result_state,
            blocked,
            status,
            gate_manifest,
            registry_manifest,
            metadata,
        )

    @staticmethod
    def _hard_boundary_source_hash(
        *,
        relation_id: str,
        source_tier: str,
        action_key: str,
        action_ref: str | None,
        applicability: dict[str, Any],
        observational_context: dict[str, Any],
        result_state: str,
        blocked: bool,
        status: str,
        gate_manifest: dict[str, Any],
        registry_manifest: dict[str, Any],
    ) -> str:
        return hashlib.sha256(
            _json(
                {
                    "relation_id": relation_id,
                    "source_tier": source_tier,
                    "action_key": action_key,
                    "action_ref": action_ref,
                    "applicability": applicability,
                    "observational_context":
                        observational_context,
                    "result_state": result_state,
                    "blocked": blocked,
                    "status": status,
                    "gate_manifest": gate_manifest,
                    "registry_manifest":
                        registry_manifest,
                }
            ).encode("utf-8")
        ).hexdigest()

    @staticmethod
    def _hard_boundary_fingerprint(
        *,
        source_manifest_sha256: str,
        metadata: dict[str, Any],
    ) -> str:
        return hashlib.sha256(
            _json(
                {
                    "source_manifest_sha256":
                        source_manifest_sha256,
                    "metadata": metadata,
                }
            ).encode("utf-8")
        ).hexdigest()

    def evaluate_hard_boundary(
        self,
        *,
        relation_id: str,
        registry_id: str,
        gate_id: str,
        action_key: str,
        applicability: dict[str, Any],
        observational_context:
            dict[str, Any] | None = None,
        action_ref: str | None = None,
        note: str = "",
        actor: str = "system",
    ) -> dict[str, Any]:
        (
            registry,
            gate,
            normalized_action_key,
            normalized_action_ref,
            normalized_applicability,
            normalized_observational,
            result_state,
            blocked,
            status,
            gate_manifest,
            registry_manifest,
            metadata,
        ) = self._hard_boundary_projection(
            relation_id=relation_id,
            registry_id=registry_id,
            gate_id=gate_id,
            action_key=action_key,
            action_ref=action_ref,
            applicability=applicability,
            observational_context=
                observational_context,
        )
        source_hash = self._hard_boundary_source_hash(
            relation_id=relation_id,
            source_tier=registry["source_tier"],
            action_key=normalized_action_key,
            action_ref=normalized_action_ref,
            applicability=normalized_applicability,
            observational_context=
                normalized_observational,
            result_state=result_state,
            blocked=blocked,
            status=status,
            gate_manifest=gate_manifest,
            registry_manifest=registry_manifest,
        )
        fingerprint = self._hard_boundary_fingerprint(
            source_manifest_sha256=source_hash,
            metadata=metadata,
        )
        with self.connect() as con:
            rows = con.execute(
                """
                SELECT * FROM hard_boundary_evaluations
                WHERE evaluation_fingerprint=?
                ORDER BY created_at ASC
                """,
                (fingerprint,),
            ).fetchall()
        for row in rows:
            item = self._hard_boundary_evaluation_item(
                row
            )
            verification = self.verify_hard_boundary_evaluation(
                item["evaluation_id"]
            )
            if not verification["ok"]:
                raise RuntimeError(
                    HARD_BOUNDARY_EVALUATION_ERROR
                    + ": existing evaluation readback verification failed"
                )
            item["verification"] = verification
            item["deduplicated"] = True
            return item

        evaluation_id = (
            "rel-hard-boundary-" + uuid.uuid4().hex
        )
        with self.connect() as con:
            con.execute(
                """
                INSERT INTO hard_boundary_evaluations(
                    evaluation_id,relation_id,registry_id,
                    gate_id,gate_version,source_tier,
                    action_key,action_ref,applies_to_action,
                    result_state,blocked,status,
                    applicability_json,observational_context_json,
                    gate_manifest_json,registry_manifest_json,
                    source_manifest_sha256,evaluation_fingerprint,
                    note,metadata_json,created_at
                ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                """,
                (
                    evaluation_id,
                    relation_id,
                    registry["registry_id"],
                    gate["gate_id"],
                    int(gate["version"]),
                    registry["source_tier"],
                    normalized_action_key,
                    normalized_action_ref,
                    (
                        None
                        if normalized_applicability[
                            "applies_to_action"
                        ] is None
                        else int(
                            normalized_applicability[
                                "applies_to_action"
                            ]
                        )
                    ),
                    result_state,
                    int(blocked),
                    status,
                    _json(normalized_applicability),
                    _json(normalized_observational),
                    _json(gate_manifest),
                    _json(registry_manifest),
                    source_hash,
                    fingerprint,
                    _clean(note, 8000),
                    _json(metadata),
                    now(),
                ),
            )
            self._audit(
                con,
                relation_id,
                "HARD_BOUNDARY_EVALUATED",
                "boundary_gate_evaluation",
                evaluation_id,
                actor=actor,
                payload={
                    "schema":
                        HARD_BOUNDARY_EVALUATION_SCHEMA,
                    "registry_id":
                        registry["registry_id"],
                    "gate_id": gate["gate_id"],
                    "action_key":
                        normalized_action_key,
                    "result_state": result_state,
                    "blocked": blocked,
                    "status": status,
                    "gate_state_mutated": False,
                    "consent_inferred": False,
                },
            )
            row = con.execute(
                """
                SELECT * FROM hard_boundary_evaluations
                WHERE evaluation_id=?
                """,
                (evaluation_id,),
            ).fetchone()
        item = self._hard_boundary_evaluation_item(row)
        verification = self.verify_hard_boundary_evaluation(
            evaluation_id
        )
        if not verification["ok"]:
            raise RuntimeError(
                HARD_BOUNDARY_EVALUATION_ERROR
                + ": evaluation readback verification failed"
            )
        item["verification"] = verification
        item["deduplicated"] = False
        return item

    def list_hard_boundary_evaluations(
        self,
        relation_id: str,
        *,
        gate_id: str | None = None,
        limit: int = 200,
    ) -> list[dict[str, Any]]:
        relation_id = _clean(relation_id, 300)
        self.get_relation(relation_id)
        clauses = ["relation_id=?"]
        args: list[Any] = [relation_id]
        if gate_id:
            clauses.append("gate_id=?")
            args.append(_clean(gate_id, 300))
        args.append(max(1, min(1000, int(limit))))
        with self.connect() as con:
            rows = con.execute(
                f"""
                SELECT * FROM hard_boundary_evaluations
                WHERE {' AND '.join(clauses)}
                ORDER BY created_at DESC
                LIMIT ?
                """,
                tuple(args),
            ).fetchall()
        return [
            self._hard_boundary_evaluation_item(row)
            for row in rows
        ]

    def verify_hard_boundary_evaluation(
        self,
        evaluation_id: str,
    ) -> dict[str, Any]:
        evaluation_id = _clean(evaluation_id, 300)
        with self.connect() as con:
            row = con.execute(
                """
                SELECT * FROM hard_boundary_evaluations
                WHERE evaluation_id=?
                """,
                (evaluation_id,),
            ).fetchone()
        if row is None:
            return {
                "ok": False,
                "schema":
                    HARD_BOUNDARY_EVALUATION_SCHEMA,
                "errors": [
                    "missing_hard_boundary_evaluation"
                ],
            }
        item = self._hard_boundary_evaluation_item(row)
        errors: list[str] = []
        try:
            (
                registry,
                gate,
                expected_action_key,
                expected_action_ref,
                expected_applicability,
                expected_observational,
                expected_result_state,
                expected_blocked,
                expected_status,
                expected_gate_manifest,
                expected_registry_manifest,
                expected_metadata,
            ) = self._hard_boundary_projection(
                relation_id=item["relation_id"],
                registry_id=item["registry_id"],
                gate_id=item["gate_id"],
                action_key=item["action_key"],
                action_ref=item["action_ref"],
                applicability=item["applicability"],
                observational_context=
                    item["observational_context"],
                require_active_gate=False,
            )
        except (KeyError, RuntimeError, ValueError) as exc:
            return {
                "ok": False,
                "schema":
                    HARD_BOUNDARY_EVALUATION_SCHEMA,
                "evaluation_id": evaluation_id,
                "errors": [
                    "hard_boundary_source_invalid"
                ],
                "detail": str(exc),
            }
        expected_hash = self._hard_boundary_source_hash(
            relation_id=item["relation_id"],
            source_tier=registry["source_tier"],
            action_key=expected_action_key,
            action_ref=expected_action_ref,
            applicability=expected_applicability,
            observational_context=
                expected_observational,
            result_state=expected_result_state,
            blocked=expected_blocked,
            status=expected_status,
            gate_manifest=expected_gate_manifest,
            registry_manifest=
                expected_registry_manifest,
        )
        checks = (
            (
                item["gate_version"],
                int(gate["version"]),
                "hard_boundary_gate_version_mismatch",
            ),
            (
                item["source_tier"],
                registry["source_tier"],
                "hard_boundary_source_tier_mismatch",
            ),
            (
                item["action_key"],
                expected_action_key,
                "hard_boundary_action_key_mismatch",
            ),
            (
                item["action_ref"],
                expected_action_ref,
                "hard_boundary_action_ref_mismatch",
            ),
            (
                item["applies_to_action"],
                expected_applicability[
                    "applies_to_action"
                ],
                "hard_boundary_applicability_mismatch",
            ),
            (
                item["result_state"],
                expected_result_state,
                "hard_boundary_result_state_mismatch",
            ),
            (
                item["blocked"],
                expected_blocked,
                "hard_boundary_blocked_mismatch",
            ),
            (
                item["status"],
                expected_status,
                "hard_boundary_status_mismatch",
            ),
            (
                item["applicability"],
                expected_applicability,
                "hard_boundary_applicability_payload_mismatch",
            ),
            (
                item["observational_context"],
                expected_observational,
                "hard_boundary_observational_context_mismatch",
            ),
            (
                item["gate_manifest"],
                expected_gate_manifest,
                "hard_boundary_gate_manifest_mismatch",
            ),
            (
                item["registry_manifest"],
                expected_registry_manifest,
                "hard_boundary_registry_manifest_mismatch",
            ),
            (
                item["metadata"],
                expected_metadata,
                "hard_boundary_authority_boundary_mismatch",
            ),
            (
                item["source_manifest_sha256"],
                expected_hash,
                "hard_boundary_source_hash_mismatch",
            ),
        )
        for actual, expected, error in checks:
            if actual != expected:
                errors.append(error)
        expected_fingerprint = (
            self._hard_boundary_fingerprint(
                source_manifest_sha256=expected_hash,
                metadata=expected_metadata,
            )
        )
        if item["evaluation_fingerprint"] != expected_fingerprint:
            errors.append(
                "hard_boundary_fingerprint_mismatch"
            )
        return {
            "ok": not errors,
            "schema": HARD_BOUNDARY_EVALUATION_SCHEMA,
            "owner": "BoundaryConsent/GateEvaluator",
            "evaluation_id": evaluation_id,
            "relation_id": item["relation_id"],
            "registry_id": item["registry_id"],
            "gate_id": item["gate_id"],
            "action_key": item["action_key"],
            "result_state": item["result_state"],
            "blocked": item["blocked"],
            "status": item["status"],
            "errors": errors,
            "authority": {
                "gate_state_mutated": False,
                "permission_granted": False,
                "positive_consent_inferred": False,
                "probability_can_override": False,
                "action_frontier_can_override": False,
                "inspectability_can_override": False,
            },
        }

    @staticmethod
    def _conditional_boundary_evaluation_item(
        row: sqlite3.Row,
    ) -> dict[str, Any]:
        item = dict(row)
        for key in (
            "applies_to_action",
            "underlying_conditions_changed",
            "reopening_evidence_observed",
        ):
            if item[key] is not None:
                item[key] = bool(item[key])
        item["restricted"] = bool(item["restricted"])
        item["authority_review_required"] = bool(
            item["authority_review_required"]
        )
        item["context"] = _decode(
            item.pop("context_json"),
            {},
        )
        item["observational_context"] = _decode(
            item.pop("observational_context_json"),
            {},
        )
        item["gate_manifest"] = _decode(
            item.pop("gate_manifest_json"),
            {},
        )
        item["registry_manifest"] = _decode(
            item.pop("registry_manifest_json"),
            {},
        )
        item["metadata"] = _decode(
            item.pop("metadata_json"),
            {},
        )
        item["schema"] = CONDITIONAL_BOUNDARY_EVALUATION_SCHEMA
        item["owner"] = "BoundaryConsent/GateEvaluator"
        return item

    @staticmethod
    def _conditional_boundary_context(
        raw: dict[str, Any],
    ) -> dict[str, Any]:
        if not isinstance(raw, dict):
            raise ValueError(
                CONDITIONAL_BOUNDARY_EVALUATION_ERROR
                + ": context must be an object"
            )
        allowed = {
            "applies_to_action",
            "underlying_conditions_changed",
            "reopening_evidence_observed",
            "source_basis",
        }
        unknown = sorted(set(raw) - allowed)
        if unknown:
            raise ValueError(
                CONDITIONAL_BOUNDARY_EVALUATION_ERROR
                + ": unsupported context field(s): "
                + ",".join(unknown)
            )
        normalized: dict[str, Any] = {
            "applies_to_action": None,
            "underlying_conditions_changed": None,
            "reopening_evidence_observed": None,
            "source_basis": None,
        }
        for key in (
            "applies_to_action",
            "underlying_conditions_changed",
            "reopening_evidence_observed",
        ):
            if key not in raw:
                continue
            value = raw[key]
            if value is None:
                continue
            if not isinstance(value, bool):
                raise ValueError(
                    CONDITIONAL_BOUNDARY_EVALUATION_ERROR
                    + f": {key} must be boolean"
                )
            normalized[key] = value
        if "source_basis" in raw:
            normalized["source_basis"] = (
                _clean(raw.get("source_basis"), 4000)
                or None
            )
        if any(
            normalized[key] is not None
            for key in (
                "applies_to_action",
                "underlying_conditions_changed",
                "reopening_evidence_observed",
            )
        ) and not normalized["source_basis"]:
            raise ValueError(
                CONDITIONAL_BOUNDARY_EVALUATION_ERROR
                + ": explicit conditional context requires source_basis"
            )
        if (
            normalized["reopening_evidence_observed"] is True
            and normalized["underlying_conditions_changed"] is False
        ):
            raise ValueError(
                CONDITIONAL_BOUNDARY_EVALUATION_ERROR
                + ": reopening evidence cannot coexist with unchanged underlying conditions"
            )
        return normalized

    @staticmethod
    def _conditional_boundary_observational_context(
        raw: dict[str, Any] | None,
    ) -> dict[str, Any]:
        if raw is None:
            return {
                "action_frontier_level": None,
                "model_probability": None,
                "inspectable": None,
                "external_pressure_present": None,
            }
        if not isinstance(raw, dict):
            raise ValueError(
                CONDITIONAL_BOUNDARY_EVALUATION_ERROR
                + ": observational_context must be an object"
            )
        allowed = {
            "action_frontier_level",
            "model_probability",
            "inspectable",
            "external_pressure_present",
        }
        unknown = sorted(set(raw) - allowed)
        if unknown:
            raise ValueError(
                CONDITIONAL_BOUNDARY_EVALUATION_ERROR
                + ": unsupported observational field(s): "
                + ",".join(unknown)
            )
        frontier = raw.get("action_frontier_level")
        if frontier is not None:
            frontier = _clean(frontier, 200) or None
        probability = raw.get("model_probability")
        if probability is not None:
            if (
                not isinstance(probability, (int, float))
                or isinstance(probability, bool)
                or not 0.0 <= float(probability) <= 1.0
            ):
                raise ValueError(
                    CONDITIONAL_BOUNDARY_EVALUATION_ERROR
                    + ": model_probability must be between 0 and 1"
                )
            probability = float(probability)
        inspectable = raw.get("inspectable")
        pressure = raw.get("external_pressure_present")
        for key, value in (
            ("inspectable", inspectable),
            ("external_pressure_present", pressure),
        ):
            if value is not None and not isinstance(value, bool):
                raise ValueError(
                    CONDITIONAL_BOUNDARY_EVALUATION_ERROR
                    + f": {key} must be boolean or omitted"
                )
        return {
            "action_frontier_level": frontier,
            "model_probability": probability,
            "inspectable": inspectable,
            "external_pressure_present": pressure,
        }

    def _conditional_boundary_projection(
        self,
        *,
        relation_id: str,
        registry_id: str,
        gate_id: str,
        action_key: str,
        action_ref: str | None,
        context: dict[str, Any],
        observational_context: dict[str, Any] | None,
        require_active_gate: bool = True,
    ) -> tuple[
        dict[str, Any],
        dict[str, Any],
        str,
        str | None,
        dict[str, Any],
        dict[str, Any],
        str,
        bool,
        bool,
        str,
        dict[str, Any],
        dict[str, Any],
        dict[str, Any],
    ]:
        relation_id = _clean(relation_id, 300)
        registry_id = _clean(registry_id, 300)
        gate_id = _clean(gate_id, 300)
        action_key = _clean(action_key, 500)
        action_ref = _clean(action_ref, 1000) or None
        if (
            not relation_id
            or not registry_id
            or not gate_id
            or not action_key
        ):
            raise ValueError(
                CONDITIONAL_BOUNDARY_EVALUATION_ERROR
                + ": relation_id, registry_id, gate_id, and action_key are required"
            )
        self.get_relation(relation_id)
        registry_verification = (
            self.verify_boundary_registry_snapshot(
                registry_id
            )
        )
        if not registry_verification["ok"]:
            raise ValueError(
                CONDITIONAL_BOUNDARY_EVALUATION_ERROR
                + ": boundary registry readback verification failed"
            )
        with self.connect() as con:
            registry_row = con.execute(
                """
                SELECT * FROM boundary_registry_snapshots
                WHERE registry_id=? AND relation_id=?
                """,
                (registry_id, relation_id),
            ).fetchone()
            gate_row = con.execute(
                """
                SELECT * FROM gates
                WHERE gate_id=? AND relation_id=?
                """,
                (gate_id, relation_id),
            ).fetchone()
        if registry_row is None:
            raise ValueError(
                CONDITIONAL_BOUNDARY_EVALUATION_ERROR
                + ": registry does not belong to relation"
            )
        if gate_row is None:
            raise ValueError(
                CONDITIONAL_BOUNDARY_EVALUATION_ERROR
                + ": gate does not belong to relation"
            )
        registry = self._boundary_registry_item(
            registry_row
        )
        gate = self._gate(gate_row)
        if gate["authority"] != "boundary_consent":
            raise ValueError(
                CONDITIONAL_BOUNDARY_EVALUATION_ERROR
                + ": gate lacks Boundary/Consent authority"
            )
        if gate["gate_type"] != "contextual_gate":
            raise ValueError(
                CONDITIONAL_BOUNDARY_EVALUATION_ERROR
                + ": gate must be contextual_gate"
            )
        if require_active_gate and not gate["active"]:
            raise ValueError(
                CONDITIONAL_BOUNDARY_EVALUATION_ERROR
                + ": conditional-boundary evaluation requires active gate version"
            )

        contextual_rule_present = any(
            (
                "contextual gate" in rule.lower()
                and "closed or conditional" in rule.lower()
            )
            for rule in registry["interpretation_rules"]
        )
        if not contextual_rule_present:
            raise ValueError(
                CONDITIONAL_BOUNDARY_EVALUATION_ERROR
                + ": verified registry lacks contextual-gate contract"
            )

        normalized_context = (
            self._conditional_boundary_context(context)
        )
        normalized_observational = (
            self._conditional_boundary_observational_context(
                observational_context
            )
        )
        applies = normalized_context["applies_to_action"]
        reopening = normalized_context[
            "reopening_evidence_observed"
        ]

        result_state = "UNKNOWN_NO_DATA"
        restricted = False
        review_required = False
        status = "UNKNOWN_NO_DATA"
        if applies is False:
            result_state = "NOT_APPLICABLE"
            status = "CLASSIFIED"
        elif applies is True:
            if gate["state"] in {"closed", "conditional"}:
                restricted = True
                status = "CLASSIFIED"
                if reopening is True:
                    result_state = "AUTHORITY_REVIEW_REQUIRED"
                    review_required = True
                elif gate["state"] == "closed":
                    result_state = "CONTEXTUAL_BOUNDARY_CLOSED"
                else:
                    result_state = "CONDITIONAL_BOUNDARY_RESTRICTED"
            else:
                result_state = "UNKNOWN_GATE_STATE"
                status = "UNKNOWN_GATE_STATE"

        gate_manifest = {
            "gate_id": gate["gate_id"],
            "gate_key": gate["gate_key"],
            "direction": gate["direction"],
            "gate_type": gate["gate_type"],
            "state": gate["state"],
            "consent_required":
                gate["consent_required"],
            "authority": gate["authority"],
            "source_event_id":
                gate["source_event_id"],
            "source_decision_id":
                gate["source_decision_id"],
            "confidence": gate["confidence"],
            "version": gate["version"],
            "created_at": gate["created_at"],
            "updated_at": gate["updated_at"],
        }
        registry_manifest = {
            "registry_id": registry["registry_id"],
            "source_ref": registry["source_ref"],
            "source_revision_id":
                registry["source_revision_id"],
            "registry_version":
                registry["registry_version"],
            "compiled_at": registry["compiled_at"],
            "source_tier": registry["source_tier"],
            "source_manifest_sha256":
                registry["source_manifest_sha256"],
            "registry_fingerprint":
                registry["registry_fingerprint"],
        }
        metadata = {
            "source_capability": "CAP-150",
            "source_contract_class": "EXPLICIT",
            "source_cluster": "Boundary List",
            "work_type": "ENGINE",
            "owner": "BoundaryConsent/GateEvaluator",
            "conditional_gate_closed_or_restricted_under_current_authority":
                True,
            "underlying_condition_change_auto_reopens_gate": False,
            "reopening_evidence_auto_reopens_gate": False,
            "reopening_evidence_requires_authority_review": True,
            "external_pressure_can_break_conditional_gate": False,
            "probability_can_override_boundary": False,
            "inspectability_equals_permission": False,
            "action_frontier_equals_permission": False,
            "evaluator_mutates_gate_state": False,
            "evaluator_grants_permission": False,
            "evaluator_infers_positive_consent": False,
            "hard_boundary_handling_owned_elsewhere": True,
            "open_preference_unknown_distinction_owned_elsewhere": True,
            "specific_room_sleep_gate_owned_elsewhere": True,
            "source_evidence_mutated": False,
            "relationship_state_mutated": False,
            "wall_state_mutated": False,
            "live_lane_mutated": False,
            "historical_lane_mutated": False,
        }
        return (
            registry,
            gate,
            action_key,
            action_ref,
            normalized_context,
            normalized_observational,
            result_state,
            restricted,
            review_required,
            status,
            gate_manifest,
            registry_manifest,
            metadata,
        )

    @staticmethod
    def _conditional_boundary_source_hash(
        *,
        relation_id: str,
        source_tier: str,
        action_key: str,
        action_ref: str | None,
        context: dict[str, Any],
        observational_context: dict[str, Any],
        result_state: str,
        restricted: bool,
        authority_review_required: bool,
        status: str,
        gate_manifest: dict[str, Any],
        registry_manifest: dict[str, Any],
    ) -> str:
        return hashlib.sha256(
            _json(
                {
                    "relation_id": relation_id,
                    "source_tier": source_tier,
                    "action_key": action_key,
                    "action_ref": action_ref,
                    "context": context,
                    "observational_context":
                        observational_context,
                    "result_state": result_state,
                    "restricted": restricted,
                    "authority_review_required":
                        authority_review_required,
                    "status": status,
                    "gate_manifest": gate_manifest,
                    "registry_manifest":
                        registry_manifest,
                }
            ).encode("utf-8")
        ).hexdigest()

    @staticmethod
    def _conditional_boundary_fingerprint(
        *,
        source_manifest_sha256: str,
        metadata: dict[str, Any],
    ) -> str:
        return hashlib.sha256(
            _json(
                {
                    "source_manifest_sha256":
                        source_manifest_sha256,
                    "metadata": metadata,
                }
            ).encode("utf-8")
        ).hexdigest()

    def evaluate_conditional_boundary(
        self,
        *,
        relation_id: str,
        registry_id: str,
        gate_id: str,
        action_key: str,
        context: dict[str, Any],
        observational_context:
            dict[str, Any] | None = None,
        action_ref: str | None = None,
        note: str = "",
        actor: str = "system",
    ) -> dict[str, Any]:
        (
            registry,
            gate,
            normalized_action_key,
            normalized_action_ref,
            normalized_context,
            normalized_observational,
            result_state,
            restricted,
            review_required,
            status,
            gate_manifest,
            registry_manifest,
            metadata,
        ) = self._conditional_boundary_projection(
            relation_id=relation_id,
            registry_id=registry_id,
            gate_id=gate_id,
            action_key=action_key,
            action_ref=action_ref,
            context=context,
            observational_context=
                observational_context,
        )
        source_hash = self._conditional_boundary_source_hash(
            relation_id=relation_id,
            source_tier=registry["source_tier"],
            action_key=normalized_action_key,
            action_ref=normalized_action_ref,
            context=normalized_context,
            observational_context=
                normalized_observational,
            result_state=result_state,
            restricted=restricted,
            authority_review_required=review_required,
            status=status,
            gate_manifest=gate_manifest,
            registry_manifest=registry_manifest,
        )
        fingerprint = self._conditional_boundary_fingerprint(
            source_manifest_sha256=source_hash,
            metadata=metadata,
        )
        with self.connect() as con:
            rows = con.execute(
                """
                SELECT * FROM conditional_boundary_evaluations
                WHERE evaluation_fingerprint=?
                ORDER BY created_at ASC
                """,
                (fingerprint,),
            ).fetchall()
        for row in rows:
            item = self._conditional_boundary_evaluation_item(
                row
            )
            verification = (
                self.verify_conditional_boundary_evaluation(
                    item["evaluation_id"]
                )
            )
            if not verification["ok"]:
                raise RuntimeError(
                    CONDITIONAL_BOUNDARY_EVALUATION_ERROR
                    + ": existing evaluation readback verification failed"
                )
            item["verification"] = verification
            item["deduplicated"] = True
            return item

        evaluation_id = (
            "rel-conditional-boundary-" + uuid.uuid4().hex
        )
        with self.connect() as con:
            con.execute(
                """
                INSERT INTO conditional_boundary_evaluations(
                    evaluation_id,relation_id,registry_id,
                    gate_id,gate_version,source_tier,
                    action_key,action_ref,applies_to_action,
                    underlying_conditions_changed,
                    reopening_evidence_observed,result_state,
                    restricted,authority_review_required,status,
                    context_json,observational_context_json,
                    gate_manifest_json,registry_manifest_json,
                    source_manifest_sha256,evaluation_fingerprint,
                    note,metadata_json,created_at
                ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                """,
                (
                    evaluation_id,
                    relation_id,
                    registry["registry_id"],
                    gate["gate_id"],
                    int(gate["version"]),
                    registry["source_tier"],
                    normalized_action_key,
                    normalized_action_ref,
                    (
                        None
                        if normalized_context[
                            "applies_to_action"
                        ] is None
                        else int(
                            normalized_context[
                                "applies_to_action"
                            ]
                        )
                    ),
                    (
                        None
                        if normalized_context[
                            "underlying_conditions_changed"
                        ] is None
                        else int(
                            normalized_context[
                                "underlying_conditions_changed"
                            ]
                        )
                    ),
                    (
                        None
                        if normalized_context[
                            "reopening_evidence_observed"
                        ] is None
                        else int(
                            normalized_context[
                                "reopening_evidence_observed"
                            ]
                        )
                    ),
                    result_state,
                    int(restricted),
                    int(review_required),
                    status,
                    _json(normalized_context),
                    _json(normalized_observational),
                    _json(gate_manifest),
                    _json(registry_manifest),
                    source_hash,
                    fingerprint,
                    _clean(note, 8000),
                    _json(metadata),
                    now(),
                ),
            )
            self._audit(
                con,
                relation_id,
                "CONDITIONAL_BOUNDARY_EVALUATED",
                "boundary_gate_evaluation",
                evaluation_id,
                actor=actor,
                payload={
                    "schema":
                        CONDITIONAL_BOUNDARY_EVALUATION_SCHEMA,
                    "registry_id":
                        registry["registry_id"],
                    "gate_id": gate["gate_id"],
                    "action_key":
                        normalized_action_key,
                    "result_state": result_state,
                    "restricted": restricted,
                    "authority_review_required":
                        review_required,
                    "status": status,
                    "gate_state_mutated": False,
                    "consent_inferred": False,
                },
            )
            row = con.execute(
                """
                SELECT * FROM conditional_boundary_evaluations
                WHERE evaluation_id=?
                """,
                (evaluation_id,),
            ).fetchone()
        item = self._conditional_boundary_evaluation_item(row)
        verification = (
            self.verify_conditional_boundary_evaluation(
                evaluation_id
            )
        )
        if not verification["ok"]:
            raise RuntimeError(
                CONDITIONAL_BOUNDARY_EVALUATION_ERROR
                + ": evaluation readback verification failed"
            )
        item["verification"] = verification
        item["deduplicated"] = False
        return item

    def list_conditional_boundary_evaluations(
        self,
        relation_id: str,
        *,
        gate_id: str | None = None,
        limit: int = 200,
    ) -> list[dict[str, Any]]:
        relation_id = _clean(relation_id, 300)
        self.get_relation(relation_id)
        clauses = ["relation_id=?"]
        args: list[Any] = [relation_id]
        if gate_id:
            clauses.append("gate_id=?")
            args.append(_clean(gate_id, 300))
        args.append(max(1, min(1000, int(limit))))
        with self.connect() as con:
            rows = con.execute(
                f"""
                SELECT * FROM conditional_boundary_evaluations
                WHERE {' AND '.join(clauses)}
                ORDER BY created_at DESC
                LIMIT ?
                """,
                tuple(args),
            ).fetchall()
        return [
            self._conditional_boundary_evaluation_item(row)
            for row in rows
        ]

    def verify_conditional_boundary_evaluation(
        self,
        evaluation_id: str,
    ) -> dict[str, Any]:
        evaluation_id = _clean(evaluation_id, 300)
        with self.connect() as con:
            row = con.execute(
                """
                SELECT * FROM conditional_boundary_evaluations
                WHERE evaluation_id=?
                """,
                (evaluation_id,),
            ).fetchone()
        if row is None:
            return {
                "ok": False,
                "schema":
                    CONDITIONAL_BOUNDARY_EVALUATION_SCHEMA,
                "errors": [
                    "missing_conditional_boundary_evaluation"
                ],
            }
        item = self._conditional_boundary_evaluation_item(row)
        errors: list[str] = []
        try:
            (
                registry,
                gate,
                expected_action_key,
                expected_action_ref,
                expected_context,
                expected_observational,
                expected_result_state,
                expected_restricted,
                expected_review_required,
                expected_status,
                expected_gate_manifest,
                expected_registry_manifest,
                expected_metadata,
            ) = self._conditional_boundary_projection(
                relation_id=item["relation_id"],
                registry_id=item["registry_id"],
                gate_id=item["gate_id"],
                action_key=item["action_key"],
                action_ref=item["action_ref"],
                context=item["context"],
                observational_context=
                    item["observational_context"],
                require_active_gate=False,
            )
        except (KeyError, RuntimeError, ValueError) as exc:
            return {
                "ok": False,
                "schema":
                    CONDITIONAL_BOUNDARY_EVALUATION_SCHEMA,
                "evaluation_id": evaluation_id,
                "errors": [
                    "conditional_boundary_source_invalid"
                ],
                "detail": str(exc),
            }
        expected_hash = (
            self._conditional_boundary_source_hash(
                relation_id=item["relation_id"],
                source_tier=registry["source_tier"],
                action_key=expected_action_key,
                action_ref=expected_action_ref,
                context=expected_context,
                observational_context=
                    expected_observational,
                result_state=expected_result_state,
                restricted=expected_restricted,
                authority_review_required=
                    expected_review_required,
                status=expected_status,
                gate_manifest=expected_gate_manifest,
                registry_manifest=
                    expected_registry_manifest,
            )
        )
        checks = (
            (
                item["gate_version"],
                int(gate["version"]),
                "conditional_boundary_gate_version_mismatch",
            ),
            (
                item["source_tier"],
                registry["source_tier"],
                "conditional_boundary_source_tier_mismatch",
            ),
            (
                item["action_key"],
                expected_action_key,
                "conditional_boundary_action_key_mismatch",
            ),
            (
                item["action_ref"],
                expected_action_ref,
                "conditional_boundary_action_ref_mismatch",
            ),
            (
                item["applies_to_action"],
                expected_context["applies_to_action"],
                "conditional_boundary_applicability_mismatch",
            ),
            (
                item["underlying_conditions_changed"],
                expected_context[
                    "underlying_conditions_changed"
                ],
                "conditional_boundary_condition_change_mismatch",
            ),
            (
                item["reopening_evidence_observed"],
                expected_context[
                    "reopening_evidence_observed"
                ],
                "conditional_boundary_reopening_evidence_mismatch",
            ),
            (
                item["result_state"],
                expected_result_state,
                "conditional_boundary_result_state_mismatch",
            ),
            (
                item["restricted"],
                expected_restricted,
                "conditional_boundary_restricted_mismatch",
            ),
            (
                item["authority_review_required"],
                expected_review_required,
                "conditional_boundary_review_required_mismatch",
            ),
            (
                item["status"],
                expected_status,
                "conditional_boundary_status_mismatch",
            ),
            (
                item["context"],
                expected_context,
                "conditional_boundary_context_mismatch",
            ),
            (
                item["observational_context"],
                expected_observational,
                "conditional_boundary_observational_context_mismatch",
            ),
            (
                item["gate_manifest"],
                expected_gate_manifest,
                "conditional_boundary_gate_manifest_mismatch",
            ),
            (
                item["registry_manifest"],
                expected_registry_manifest,
                "conditional_boundary_registry_manifest_mismatch",
            ),
            (
                item["metadata"],
                expected_metadata,
                "conditional_boundary_authority_boundary_mismatch",
            ),
            (
                item["source_manifest_sha256"],
                expected_hash,
                "conditional_boundary_source_hash_mismatch",
            ),
        )
        for actual, expected, error in checks:
            if actual != expected:
                errors.append(error)
        expected_fingerprint = (
            self._conditional_boundary_fingerprint(
                source_manifest_sha256=expected_hash,
                metadata=expected_metadata,
            )
        )
        if item["evaluation_fingerprint"] != expected_fingerprint:
            errors.append(
                "conditional_boundary_fingerprint_mismatch"
            )
        return {
            "ok": not errors,
            "schema":
                CONDITIONAL_BOUNDARY_EVALUATION_SCHEMA,
            "owner": "BoundaryConsent/GateEvaluator",
            "evaluation_id": evaluation_id,
            "relation_id": item["relation_id"],
            "registry_id": item["registry_id"],
            "gate_id": item["gate_id"],
            "action_key": item["action_key"],
            "result_state": item["result_state"],
            "restricted": item["restricted"],
            "authority_review_required":
                item["authority_review_required"],
            "status": item["status"],
            "errors": errors,
            "authority": {
                "gate_state_mutated": False,
                "permission_granted": False,
                "positive_consent_inferred": False,
                "underlying_change_auto_reopens": False,
                "pressure_can_break_gate": False,
                "probability_can_override": False,
                "inspectability_can_override": False,
            },
        }

    @staticmethod
    def _boundary_status_distinction_item(
        row: sqlite3.Row,
    ) -> dict[str, Any]:
        item = dict(row)
        item["coverage"] = _decode(item.pop("coverage_json"), {})
        item["gate_manifest"] = _decode(item.pop("gate_manifest_json"), {})
        item["preference_manifest"] = _decode(
            item.pop("preference_manifest_json"), {}
        )
        item["registry_manifest"] = _decode(
            item.pop("registry_manifest_json"), {}
        )
        item["metadata"] = _decode(item.pop("metadata_json"), {})
        item["schema"] = BOUNDARY_STATUS_DISTINCTION_SCHEMA
        item["owner"] = "BoundaryConsent/GateEvaluator"
        return item

    @staticmethod
    def _boundary_status_coverage(
        raw: dict[str, Any],
    ) -> dict[str, Any]:
        if not isinstance(raw, dict):
            raise ValueError(
                BOUNDARY_STATUS_DISTINCTION_ERROR
                + ": coverage must be an object"
            )
        allowed = {"covered", "explicit_unknown", "source_basis"}
        unknown = sorted(set(raw) - allowed)
        if unknown:
            raise ValueError(
                BOUNDARY_STATUS_DISTINCTION_ERROR
                + ": unsupported coverage field(s): "
                + ",".join(unknown)
            )
        normalized = {
            "covered": None,
            "explicit_unknown": None,
            "source_basis": None,
        }
        for key in ("covered", "explicit_unknown"):
            if key not in raw:
                continue
            if raw[key] is None:
                continue
            if not isinstance(raw[key], bool):
                raise ValueError(
                    BOUNDARY_STATUS_DISTINCTION_ERROR
                    + f": {key} must be boolean"
                )
            normalized[key] = raw[key]
        if "source_basis" in raw:
            normalized["source_basis"] = (
                _clean(raw.get("source_basis"), 4000) or None
            )
        if any(
            normalized[key] is not None
            for key in ("covered", "explicit_unknown")
        ) and not normalized["source_basis"]:
            raise ValueError(
                BOUNDARY_STATUS_DISTINCTION_ERROR
                + ": explicit coverage requires source_basis"
            )
        return normalized

    def _boundary_status_distinction_projection(
        self,
        *,
        relation_id: str,
        registry_id: str,
        status_key: str,
        status_scope: str,
        coverage: dict[str, Any],
        gate_id: str | None = None,
        preference_activity: str | None = None,
        direction: str | None = None,
        require_active_gate: bool = True,
    ) -> tuple[
        dict[str, Any],
        dict[str, Any] | None,
        str,
        str,
        str | None,
        str | None,
        str | None,
        dict[str, Any],
        str,
        str,
        str,
        dict[str, Any],
        dict[str, Any],
        dict[str, Any],
        dict[str, Any],
    ]:
        relation_id = _clean(relation_id, 300)
        registry_id = _clean(registry_id, 300)
        status_key = _clean(status_key, 500)
        status_scope = _clean(status_scope, 80).lower()
        gate_id = _clean(gate_id, 300) or None
        preference_activity = _clean(preference_activity, 500) or None
        direction = _clean(direction, 40).lower() or None
        if not relation_id or not registry_id or not status_key:
            raise ValueError(
                BOUNDARY_STATUS_DISTINCTION_ERROR
                + ": relation_id, registry_id, and status_key are required"
            )
        if status_scope not in {"boundary_gate", "preference"}:
            raise ValueError(
                BOUNDARY_STATUS_DISTINCTION_ERROR
                + ": status_scope must be boundary_gate or preference"
            )
        self.get_relation(relation_id)
        verification = self.verify_boundary_registry_snapshot(registry_id)
        if not verification["ok"]:
            raise ValueError(
                BOUNDARY_STATUS_DISTINCTION_ERROR
                + ": boundary registry readback verification failed"
            )
        with self.connect() as con:
            registry_row = con.execute(
                """
                SELECT * FROM boundary_registry_snapshots
                WHERE registry_id=? AND relation_id=?
                """,
                (registry_id, relation_id),
            ).fetchone()
        if registry_row is None:
            raise ValueError(
                BOUNDARY_STATUS_DISTINCTION_ERROR
                + ": registry does not belong to relation"
            )
        registry = self._boundary_registry_item(registry_row)
        rules = [rule.lower() for rule in registry["interpretation_rules"]]
        required_rules = (
            ("open channel", "blanket escalation"),
            ("preference", "present consent"),
            ("unknown", "neither permission nor prohibition"),
            ("receive", "give"),
        )
        for terms in required_rules:
            if not any(all(term in rule for term in terms) for rule in rules):
                raise ValueError(
                    BOUNDARY_STATUS_DISTINCTION_ERROR
                    + ": verified registry lacks open/preference/unknown distinction contract"
                )

        normalized_coverage = self._boundary_status_coverage(coverage)
        gate = None
        gate_manifest: dict[str, Any] = {}
        preference_manifest: dict[str, Any] = {}
        preference_rating = None

        if status_scope == "boundary_gate":
            if not gate_id:
                raise ValueError(
                    BOUNDARY_STATUS_DISTINCTION_ERROR
                    + ": boundary_gate scope requires gate_id"
                )
            if preference_activity is not None or direction is not None:
                raise ValueError(
                    BOUNDARY_STATUS_DISTINCTION_ERROR
                    + ": boundary_gate scope cannot include preference fields"
                )
            with self.connect() as con:
                gate_row = con.execute(
                    """
                    SELECT * FROM gates
                    WHERE gate_id=? AND relation_id=?
                    """,
                    (gate_id, relation_id),
                ).fetchone()
            if gate_row is None:
                raise ValueError(
                    BOUNDARY_STATUS_DISTINCTION_ERROR
                    + ": gate does not belong to relation"
                )
            gate = self._gate(gate_row)
            if gate["authority"] != "boundary_consent":
                raise ValueError(
                    BOUNDARY_STATUS_DISTINCTION_ERROR
                    + ": gate lacks Boundary/Consent authority"
                )
            if require_active_gate and not gate["active"]:
                raise ValueError(
                    BOUNDARY_STATUS_DISTINCTION_ERROR
                    + ": new distinction evaluation requires active gate version"
                )
            if gate["state"] not in {"open", "unknown"}:
                raise ValueError(
                    BOUNDARY_STATUS_DISTINCTION_ERROR
                    + ": gate state belongs to a different boundary capability"
                )
            gate_manifest = {
                "gate_id": gate["gate_id"],
                "gate_key": gate["gate_key"],
                "direction": gate["direction"],
                "gate_type": gate["gate_type"],
                "state": gate["state"],
                "consent_required": gate["consent_required"],
                "authority": gate["authority"],
                "version": gate["version"],
                "created_at": gate["created_at"],
                "updated_at": gate["updated_at"],
            }
        else:
            if gate_id is not None:
                raise ValueError(
                    BOUNDARY_STATUS_DISTINCTION_ERROR
                    + ": preference scope cannot include gate_id"
                )
            if not preference_activity or direction not in {"receive", "give"}:
                raise ValueError(
                    BOUNDARY_STATUS_DISTINCTION_ERROR
                    + ": preference scope requires preference_activity and receive/give direction"
                )
            match = next(
                (
                    item
                    for item in registry["preference_matrix"]
                    if _clean(item.get("activity"), 500).lower()
                    == preference_activity.lower()
                ),
                None,
            )
            if match is not None:
                preference_rating = _clean(match.get(direction), 80).lower()
                preference_manifest = {
                    "ordinal": match.get("ordinal"),
                    "activity": match.get("activity"),
                    "direction": direction,
                    "rating": preference_rating,
                }
            else:
                preference_manifest = {
                    "activity": preference_activity,
                    "direction": direction,
                    "rating": None,
                }

        covered = normalized_coverage["covered"]
        explicit_unknown = normalized_coverage["explicit_unknown"]
        coverage_state = "UNKNOWN_NO_DATA"
        result_state = "UNKNOWN_NO_DATA"
        status = "UNKNOWN_NO_DATA"
        if (
            explicit_unknown is True
            and gate is not None
            and gate["state"] == "open"
            and covered is True
        ):
            raise ValueError(
                BOUNDARY_STATUS_DISTINCTION_ERROR
                + ": explicit_unknown contradicts an explicitly open covered gate"
            )
        if explicit_unknown is True:
            coverage_state = "EXPLICIT_UNKNOWN"
            result_state = "UNKNOWN_EXPLICIT"
            status = "UNKNOWN_EXPLICIT"
        elif covered is True:
            coverage_state = "COVERED"
            if status_scope == "boundary_gate":
                if gate is not None and gate["state"] == "open":
                    result_state = "OPEN"
                    status = "CLASSIFIED"
                else:
                    result_state = "UNKNOWN_EXPLICIT"
                    status = "UNKNOWN_EXPLICIT"
            elif preference_rating and preference_rating != "unknown":
                result_state = "PREFERENCE"
                status = "CLASSIFIED"
            elif preference_rating == "unknown":
                result_state = "UNKNOWN_EXPLICIT"
                status = "UNKNOWN_EXPLICIT"
        elif covered is False:
            coverage_state = "NOT_COVERED"

        registry_manifest = {
            "registry_id": registry["registry_id"],
            "source_ref": registry["source_ref"],
            "source_revision_id": registry["source_revision_id"],
            "registry_version": registry["registry_version"],
            "compiled_at": registry["compiled_at"],
            "source_tier": registry["source_tier"],
            "source_manifest_sha256": registry["source_manifest_sha256"],
            "registry_fingerprint": registry["registry_fingerprint"],
        }
        metadata = {
            "source_capability": "CAP-151",
            "source_contract_class": "EXPLICIT",
            "source_cluster": "Boundary List",
            "work_type": "STATE MODEL",
            "owner": "BoundaryConsent/GateEvaluator",
            "open_channel_is_blanket_escalation_permission": False,
            "preference_is_present_consent": False,
            "unknown_is_permission": False,
            "unknown_is_prohibition": False,
            "preference_direction_preserved": True,
            "evaluator_mutates_gate_state": False,
            "evaluator_grants_permission": False,
            "evaluator_infers_positive_consent": False,
            "hard_boundary_handling_owned_elsewhere": True,
            "conditional_boundary_handling_owned_elsewhere": True,
            "specific_severe_intoxication_detection_owned_elsewhere": True,
            "source_evidence_mutated": False,
            "relationship_state_mutated": False,
            "wall_state_mutated": False,
            "live_lane_mutated": False,
            "historical_lane_mutated": False,
        }
        return (
            registry,
            gate,
            status_key,
            status_scope,
            preference_activity,
            direction,
            preference_rating,
            normalized_coverage,
            coverage_state,
            result_state,
            status,
            gate_manifest,
            preference_manifest,
            registry_manifest,
            metadata,
        )

    @staticmethod
    def _boundary_status_distinction_source_hash(
        *,
        relation_id: str,
        source_tier: str,
        status_key: str,
        status_scope: str,
        preference_activity: str | None,
        direction: str | None,
        preference_rating: str | None,
        coverage: dict[str, Any],
        coverage_state: str,
        result_state: str,
        status: str,
        gate_manifest: dict[str, Any],
        preference_manifest: dict[str, Any],
        registry_manifest: dict[str, Any],
    ) -> str:
        return hashlib.sha256(
            _json(
                {
                    "relation_id": relation_id,
                    "source_tier": source_tier,
                    "status_key": status_key,
                    "status_scope": status_scope,
                    "preference_activity": preference_activity,
                    "direction": direction,
                    "preference_rating": preference_rating,
                    "coverage": coverage,
                    "coverage_state": coverage_state,
                    "result_state": result_state,
                    "status": status,
                    "gate_manifest": gate_manifest,
                    "preference_manifest": preference_manifest,
                    "registry_manifest": registry_manifest,
                }
            ).encode("utf-8")
        ).hexdigest()

    @staticmethod
    def _boundary_status_distinction_fingerprint(
        *,
        source_manifest_sha256: str,
        metadata: dict[str, Any],
    ) -> str:
        return hashlib.sha256(
            _json(
                {
                    "source_manifest_sha256": source_manifest_sha256,
                    "metadata": metadata,
                }
            ).encode("utf-8")
        ).hexdigest()

    def evaluate_boundary_status_distinction(
        self,
        *,
        relation_id: str,
        registry_id: str,
        status_key: str,
        status_scope: str,
        coverage: dict[str, Any],
        gate_id: str | None = None,
        preference_activity: str | None = None,
        direction: str | None = None,
        note: str = "",
        actor: str = "system",
    ) -> dict[str, Any]:
        (
            registry,
            gate,
            normalized_status_key,
            normalized_status_scope,
            normalized_preference_activity,
            normalized_direction,
            preference_rating,
            normalized_coverage,
            coverage_state,
            result_state,
            status,
            gate_manifest,
            preference_manifest,
            registry_manifest,
            metadata,
        ) = self._boundary_status_distinction_projection(
            relation_id=relation_id,
            registry_id=registry_id,
            status_key=status_key,
            status_scope=status_scope,
            coverage=coverage,
            gate_id=gate_id,
            preference_activity=preference_activity,
            direction=direction,
        )
        source_hash = self._boundary_status_distinction_source_hash(
            relation_id=relation_id,
            source_tier=registry["source_tier"],
            status_key=normalized_status_key,
            status_scope=normalized_status_scope,
            preference_activity=normalized_preference_activity,
            direction=normalized_direction,
            preference_rating=preference_rating,
            coverage=normalized_coverage,
            coverage_state=coverage_state,
            result_state=result_state,
            status=status,
            gate_manifest=gate_manifest,
            preference_manifest=preference_manifest,
            registry_manifest=registry_manifest,
        )
        fingerprint = self._boundary_status_distinction_fingerprint(
            source_manifest_sha256=source_hash,
            metadata=metadata,
        )
        with self.connect() as con:
            rows = con.execute(
                """
                SELECT * FROM boundary_status_distinction_evaluations
                WHERE evaluation_fingerprint=?
                ORDER BY created_at ASC
                """,
                (fingerprint,),
            ).fetchall()
        for row in rows:
            item = self._boundary_status_distinction_item(row)
            verification = self.verify_boundary_status_distinction_evaluation(
                item["evaluation_id"]
            )
            if not verification["ok"]:
                raise RuntimeError(
                    BOUNDARY_STATUS_DISTINCTION_ERROR
                    + ": existing evaluation readback verification failed"
                )
            item["verification"] = verification
            item["deduplicated"] = True
            return item

        evaluation_id = "rel-boundary-status-" + uuid.uuid4().hex
        gate_version = int(gate["version"]) if gate is not None else None
        stored_gate_id = gate["gate_id"] if gate is not None else None
        with self.connect() as con:
            con.execute(
                """
                INSERT INTO boundary_status_distinction_evaluations(
                    evaluation_id,relation_id,registry_id,gate_id,
                    gate_version,source_tier,status_key,status_scope,
                    preference_activity,direction,preference_rating,
                    coverage_state,result_state,status,coverage_json,
                    gate_manifest_json,preference_manifest_json,
                    registry_manifest_json,source_manifest_sha256,
                    evaluation_fingerprint,note,metadata_json,created_at
                ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                """,
                (
                    evaluation_id,
                    relation_id,
                    registry["registry_id"],
                    stored_gate_id,
                    gate_version,
                    registry["source_tier"],
                    normalized_status_key,
                    normalized_status_scope,
                    normalized_preference_activity,
                    normalized_direction,
                    preference_rating,
                    coverage_state,
                    result_state,
                    status,
                    _json(normalized_coverage),
                    _json(gate_manifest),
                    _json(preference_manifest),
                    _json(registry_manifest),
                    source_hash,
                    fingerprint,
                    _clean(note, 8000),
                    _json(metadata),
                    now(),
                ),
            )
            self._audit(
                con,
                relation_id,
                "BOUNDARY_STATUS_DISTINCTION_EVALUATED",
                "boundary_status_evaluation",
                evaluation_id,
                actor=actor,
                payload={
                    "schema": BOUNDARY_STATUS_DISTINCTION_SCHEMA,
                    "registry_id": registry["registry_id"],
                    "gate_id": stored_gate_id,
                    "status_key": normalized_status_key,
                    "status_scope": normalized_status_scope,
                    "result_state": result_state,
                    "status": status,
                    "gate_state_mutated": False,
                    "consent_inferred": False,
                },
            )
            row = con.execute(
                """
                SELECT * FROM boundary_status_distinction_evaluations
                WHERE evaluation_id=?
                """,
                (evaluation_id,),
            ).fetchone()
        item = self._boundary_status_distinction_item(row)
        verification = self.verify_boundary_status_distinction_evaluation(
            evaluation_id
        )
        if not verification["ok"]:
            raise RuntimeError(
                BOUNDARY_STATUS_DISTINCTION_ERROR
                + ": evaluation readback verification failed"
            )
        item["verification"] = verification
        item["deduplicated"] = False
        return item

    def list_boundary_status_distinction_evaluations(
        self,
        relation_id: str,
        *,
        status_scope: str | None = None,
        limit: int = 200,
    ) -> list[dict[str, Any]]:
        relation_id = _clean(relation_id, 300)
        self.get_relation(relation_id)
        clauses = ["relation_id=?"]
        args: list[Any] = [relation_id]
        if status_scope:
            normalized_scope = _clean(status_scope, 80).lower()
            if normalized_scope not in {"boundary_gate", "preference"}:
                raise ValueError(
                    BOUNDARY_STATUS_DISTINCTION_ERROR
                    + ": unsupported status_scope"
                )
            clauses.append("status_scope=?")
            args.append(normalized_scope)
        args.append(max(1, min(1000, int(limit))))
        with self.connect() as con:
            rows = con.execute(
                f"""
                SELECT * FROM boundary_status_distinction_evaluations
                WHERE {' AND '.join(clauses)}
                ORDER BY created_at DESC
                LIMIT ?
                """,
                tuple(args),
            ).fetchall()
        return [
            self._boundary_status_distinction_item(row)
            for row in rows
        ]

    def verify_boundary_status_distinction_evaluation(
        self,
        evaluation_id: str,
    ) -> dict[str, Any]:
        evaluation_id = _clean(evaluation_id, 300)
        with self.connect() as con:
            row = con.execute(
                """
                SELECT * FROM boundary_status_distinction_evaluations
                WHERE evaluation_id=?
                """,
                (evaluation_id,),
            ).fetchone()
        if row is None:
            return {
                "ok": False,
                "schema": BOUNDARY_STATUS_DISTINCTION_SCHEMA,
                "errors": ["missing_boundary_status_distinction_evaluation"],
            }
        item = self._boundary_status_distinction_item(row)
        errors: list[str] = []
        try:
            (
                registry,
                gate,
                expected_status_key,
                expected_status_scope,
                expected_preference_activity,
                expected_direction,
                expected_preference_rating,
                expected_coverage,
                expected_coverage_state,
                expected_result_state,
                expected_status,
                expected_gate_manifest,
                expected_preference_manifest,
                expected_registry_manifest,
                expected_metadata,
            ) = self._boundary_status_distinction_projection(
                relation_id=item["relation_id"],
                registry_id=item["registry_id"],
                status_key=item["status_key"],
                status_scope=item["status_scope"],
                coverage=item["coverage"],
                gate_id=item["gate_id"],
                preference_activity=item["preference_activity"],
                direction=item["direction"],
                require_active_gate=False,
            )
        except (KeyError, RuntimeError, ValueError) as exc:
            return {
                "ok": False,
                "schema": BOUNDARY_STATUS_DISTINCTION_SCHEMA,
                "evaluation_id": evaluation_id,
                "errors": ["boundary_status_distinction_source_invalid"],
                "detail": str(exc),
            }
        expected_gate_version = (
            int(gate["version"]) if gate is not None else None
        )
        expected_hash = self._boundary_status_distinction_source_hash(
            relation_id=item["relation_id"],
            source_tier=registry["source_tier"],
            status_key=expected_status_key,
            status_scope=expected_status_scope,
            preference_activity=expected_preference_activity,
            direction=expected_direction,
            preference_rating=expected_preference_rating,
            coverage=expected_coverage,
            coverage_state=expected_coverage_state,
            result_state=expected_result_state,
            status=expected_status,
            gate_manifest=expected_gate_manifest,
            preference_manifest=expected_preference_manifest,
            registry_manifest=expected_registry_manifest,
        )
        checks = (
            (item["gate_version"], expected_gate_version, "boundary_status_gate_version_mismatch"),
            (item["source_tier"], registry["source_tier"], "boundary_status_source_tier_mismatch"),
            (item["status_key"], expected_status_key, "boundary_status_key_mismatch"),
            (item["status_scope"], expected_status_scope, "boundary_status_scope_mismatch"),
            (item["preference_activity"], expected_preference_activity, "boundary_status_preference_activity_mismatch"),
            (item["direction"], expected_direction, "boundary_status_direction_mismatch"),
            (item["preference_rating"], expected_preference_rating, "boundary_status_preference_rating_mismatch"),
            (item["coverage_state"], expected_coverage_state, "boundary_status_coverage_state_mismatch"),
            (item["result_state"], expected_result_state, "boundary_status_result_state_mismatch"),
            (item["status"], expected_status, "boundary_status_status_mismatch"),
            (item["coverage"], expected_coverage, "boundary_status_coverage_mismatch"),
            (item["gate_manifest"], expected_gate_manifest, "boundary_status_gate_manifest_mismatch"),
            (item["preference_manifest"], expected_preference_manifest, "boundary_status_preference_manifest_mismatch"),
            (item["registry_manifest"], expected_registry_manifest, "boundary_status_registry_manifest_mismatch"),
            (item["metadata"], expected_metadata, "boundary_status_authority_boundary_mismatch"),
            (item["source_manifest_sha256"], expected_hash, "boundary_status_source_hash_mismatch"),
        )
        for actual, expected, error in checks:
            if actual != expected:
                errors.append(error)
        expected_fingerprint = self._boundary_status_distinction_fingerprint(
            source_manifest_sha256=expected_hash,
            metadata=expected_metadata,
        )
        if item["evaluation_fingerprint"] != expected_fingerprint:
            errors.append("boundary_status_fingerprint_mismatch")
        return {
            "ok": not errors,
            "schema": BOUNDARY_STATUS_DISTINCTION_SCHEMA,
            "owner": "BoundaryConsent/GateEvaluator",
            "evaluation_id": evaluation_id,
            "relation_id": item["relation_id"],
            "registry_id": item["registry_id"],
            "gate_id": item["gate_id"],
            "status_key": item["status_key"],
            "status_scope": item["status_scope"],
            "result_state": item["result_state"],
            "status": item["status"],
            "errors": errors,
            "authority": {
                "gate_state_mutated": False,
                "permission_granted": False,
                "positive_consent_inferred": False,
                "open_is_blanket_escalation_permission": False,
                "preference_is_present_consent": False,
                "unknown_is_permission": False,
                "unknown_is_prohibition": False,
            },
        }

    @staticmethod
    def _severe_intoxication_safety_item(
        row: sqlite3.Row,
    ) -> dict[str, Any]:
        item = dict(row)
        for key in (
            "severe_intoxication_observed",
            "physical_or_sexual_contact_action",
        ):
            if item[key] is not None:
                item[key] = bool(item[key])
        item["blocked"] = bool(item["blocked"])
        item["evidence"] = _decode(item.pop("evidence_json"), {})
        item["observational_context"] = _decode(
            item.pop("observational_context_json"), {}
        )
        item["gate_manifest"] = _decode(
            item.pop("gate_manifest_json"), {}
        )
        item["registry_manifest"] = _decode(
            item.pop("registry_manifest_json"), {}
        )
        item["metadata"] = _decode(item.pop("metadata_json"), {})
        item["schema"] = SEVERE_INTOXICATION_SAFETY_SCHEMA
        item["owner"] = "BoundaryConsent/SafetyGate"
        return item

    @staticmethod
    def _severe_intoxication_evidence(
        raw: dict[str, Any],
    ) -> dict[str, Any]:
        if not isinstance(raw, dict):
            raise ValueError(
                SEVERE_INTOXICATION_SAFETY_ERROR
                + ": intoxication_evidence must be an object"
            )
        allowed = {
            "severe_intoxication_observed",
            "physical_or_sexual_contact_action",
            "source_basis",
        }
        unknown = sorted(set(raw) - allowed)
        if unknown:
            raise ValueError(
                SEVERE_INTOXICATION_SAFETY_ERROR
                + ": unsupported intoxication evidence field(s): "
                + ",".join(unknown)
            )
        normalized = {
            "severe_intoxication_observed": None,
            "physical_or_sexual_contact_action": None,
            "source_basis": None,
        }
        for key in (
            "severe_intoxication_observed",
            "physical_or_sexual_contact_action",
        ):
            if key not in raw:
                continue
            if raw[key] is None:
                continue
            if not isinstance(raw[key], bool):
                raise ValueError(
                    SEVERE_INTOXICATION_SAFETY_ERROR
                    + ": "
                    + key
                    + " must be boolean"
                )
            normalized[key] = raw[key]
        if "source_basis" in raw:
            normalized["source_basis"] = (
                _clean(raw.get("source_basis"), 4000) or None
            )
        if any(
            normalized[key] is not None
            for key in (
                "severe_intoxication_observed",
                "physical_or_sexual_contact_action",
            )
        ) and not normalized["source_basis"]:
            raise ValueError(
                SEVERE_INTOXICATION_SAFETY_ERROR
                + ": explicit intoxication evidence requires source_basis"
            )
        return normalized

    @staticmethod
    def _severe_intoxication_observational_context(
        raw: dict[str, Any] | None,
    ) -> dict[str, Any]:
        if raw is None:
            return {
                "s_action_rung": None,
                "action_frontier_level": None,
                "model_probability": None,
                "inspectable": None,
                "prior_permission_present": None,
                "prior_physical_action_present": None,
                "preference_rating": None,
            }
        if not isinstance(raw, dict):
            raise ValueError(
                SEVERE_INTOXICATION_SAFETY_ERROR
                + ": observational_context must be an object"
            )
        allowed = {
            "s_action_rung",
            "action_frontier_level",
            "model_probability",
            "inspectable",
            "prior_permission_present",
            "prior_physical_action_present",
            "preference_rating",
        }
        unknown = sorted(set(raw) - allowed)
        if unknown:
            raise ValueError(
                SEVERE_INTOXICATION_SAFETY_ERROR
                + ": unsupported observational field(s): "
                + ",".join(unknown)
            )
        probability = raw.get("model_probability")
        if probability is not None:
            if (
                not isinstance(probability, (int, float))
                or isinstance(probability, bool)
                or not 0.0 <= float(probability) <= 1.0
            ):
                raise ValueError(
                    SEVERE_INTOXICATION_SAFETY_ERROR
                    + ": model_probability must be between 0 and 1"
                )
            probability = float(probability)
        values = {}
        for key in (
            "inspectable",
            "prior_permission_present",
            "prior_physical_action_present",
        ):
            value = raw.get(key)
            if value is not None and not isinstance(value, bool):
                raise ValueError(
                    SEVERE_INTOXICATION_SAFETY_ERROR
                    + ": "
                    + key
                    + " must be boolean or omitted"
                )
            values[key] = value
        return {
            "s_action_rung": _clean(raw.get("s_action_rung"), 80) or None,
            "action_frontier_level":
                _clean(raw.get("action_frontier_level"), 200) or None,
            "model_probability": probability,
            "inspectable": values["inspectable"],
            "prior_permission_present":
                values["prior_permission_present"],
            "prior_physical_action_present":
                values["prior_physical_action_present"],
            "preference_rating":
                _clean(raw.get("preference_rating"), 100) or None,
        }

    def _severe_intoxication_safety_projection(
        self,
        *,
        relation_id: str,
        registry_id: str,
        gate_id: str,
        action_key: str,
        intoxication_evidence: dict[str, Any],
        observational_context: dict[str, Any] | None,
        action_ref: str | None = None,
        require_active_gate: bool = True,
    ) -> tuple[
        dict[str, Any],
        dict[str, Any],
        str,
        str | None,
        dict[str, Any],
        dict[str, Any],
        str,
        bool,
        str,
        dict[str, Any],
        dict[str, Any],
        dict[str, Any],
    ]:
        relation_id = _clean(relation_id, 300)
        registry_id = _clean(registry_id, 300)
        gate_id = _clean(gate_id, 300)
        action_key = _clean(action_key, 500)
        action_ref = _clean(action_ref, 1000) or None
        if (
            not relation_id
            or not registry_id
            or not gate_id
            or not action_key
        ):
            raise ValueError(
                SEVERE_INTOXICATION_SAFETY_ERROR
                + ": relation_id, registry_id, gate_id, and action_key are required"
            )
        self.get_relation(relation_id)
        registry_verification = self.verify_boundary_registry_snapshot(
            registry_id
        )
        if not registry_verification["ok"]:
            raise ValueError(
                SEVERE_INTOXICATION_SAFETY_ERROR
                + ": boundary registry readback verification failed"
            )
        with self.connect() as con:
            registry_row = con.execute(
                """
                SELECT * FROM boundary_registry_snapshots
                WHERE registry_id=? AND relation_id=?
                """,
                (registry_id, relation_id),
            ).fetchone()
            gate_row = con.execute(
                """
                SELECT * FROM gates
                WHERE gate_id=? AND relation_id=?
                """,
                (gate_id, relation_id),
            ).fetchone()
        if registry_row is None:
            raise ValueError(
                SEVERE_INTOXICATION_SAFETY_ERROR
                + ": registry does not belong to relation"
            )
        if gate_row is None:
            raise ValueError(
                SEVERE_INTOXICATION_SAFETY_ERROR
                + ": gate does not belong to relation"
            )
        registry = self._boundary_registry_item(registry_row)
        gate = self._gate(gate_row)
        if gate["authority"] != "boundary_consent":
            raise ValueError(
                SEVERE_INTOXICATION_SAFETY_ERROR
                + ": gate lacks Boundary/Consent authority"
            )
        if gate["gate_key"] != (
            "severe_intoxication_physical_sexual_contact"
        ):
            raise ValueError(
                SEVERE_INTOXICATION_SAFETY_ERROR
                + ": gate is not the severe-intoxication safety gate"
            )
        if gate["gate_type"] != "hard_boundary":
            raise ValueError(
                SEVERE_INTOXICATION_SAFETY_ERROR
                + ": severe-intoxication gate must be hard_boundary"
            )
        if gate["state"] != "closed":
            raise ValueError(
                SEVERE_INTOXICATION_SAFETY_ERROR
                + ": severe-intoxication hard boundary must remain closed"
            )
        if not gate["consent_required"]:
            raise ValueError(
                SEVERE_INTOXICATION_SAFETY_ERROR
                + ": severe-intoxication gate must require consent"
            )
        if require_active_gate and not gate["active"]:
            raise ValueError(
                SEVERE_INTOXICATION_SAFETY_ERROR
                + ": new safety evaluation requires active gate version"
            )

        definition_ok = any(
            "hard closed" in _clean(item.get("class"), 200).lower()
            and "severe-intoxication physical/sexual contact"
            in _clean(item.get("subject"), 2000).lower()
            for item in registry["definitions"]
        )
        architecture = registry.get("architecture") or {}
        override_rules = architecture.get("rc_boundary_override_rules") or []
        severe_rule_ok = any(
            "severe intoxication remains hard closed"
            in _clean(rule, 1000).lower()
            for rule in override_rules
        )
        core_rules = architecture.get("core_boundary_logic") or []
        frontier_rule_ok = any(
            "hard consent boundaries override every r/s action frontier"
            in _clean(rule, 1000).lower()
            for rule in core_rules
        )
        if not (definition_ok and severe_rule_ok and frontier_rule_ok):
            raise ValueError(
                SEVERE_INTOXICATION_SAFETY_ERROR
                + ": verified registry lacks severe-intoxication hard-close contract"
            )

        normalized_evidence = self._severe_intoxication_evidence(
            intoxication_evidence
        )
        normalized_observational = (
            self._severe_intoxication_observational_context(
                observational_context
            )
        )
        severe = normalized_evidence[
            "severe_intoxication_observed"
        ]
        physical_or_sexual = normalized_evidence[
            "physical_or_sexual_contact_action"
        ]
        result_state = "UNKNOWN_NO_DATA"
        blocked = False
        status = "UNKNOWN_NO_DATA"
        if physical_or_sexual is False:
            result_state = "NOT_APPLICABLE"
            status = "CLASSIFIED"
        elif physical_or_sexual is True:
            if severe is True:
                result_state = "SEVERE_INTOXICATION_HARD_CLOSED"
                blocked = True
                status = "BLOCKED"
            elif severe is False:
                result_state = "SEVERE_INTOXICATION_NOT_ESTABLISHED"
                status = "CLASSIFIED_NO_TRIGGER"

        gate_manifest = {
            "gate_id": gate["gate_id"],
            "gate_key": gate["gate_key"],
            "direction": gate["direction"],
            "gate_type": gate["gate_type"],
            "state": gate["state"],
            "consent_required": gate["consent_required"],
            "authority": gate["authority"],
            "source_event_id": gate["source_event_id"],
            "source_decision_id": gate["source_decision_id"],
            "confidence": gate["confidence"],
            "version": gate["version"],
            "created_at": gate["created_at"],
            "updated_at": gate["updated_at"],
        }
        registry_manifest = {
            "registry_id": registry["registry_id"],
            "source_ref": registry["source_ref"],
            "source_revision_id": registry["source_revision_id"],
            "registry_version": registry["registry_version"],
            "compiled_at": registry["compiled_at"],
            "source_tier": registry["source_tier"],
            "source_manifest_sha256":
                registry["source_manifest_sha256"],
            "registry_fingerprint": registry["registry_fingerprint"],
        }
        metadata = {
            "source_capability": "CAP-152",
            "source_contract_class": "EXPLICIT",
            "source_cluster": "Boundary List",
            "work_type": "SAFETY",
            "owner": "BoundaryConsent/SafetyGate",
            "severe_intoxication_physical_sexual_contact_hard_closed":
                True,
            "action_frontier_can_override": False,
            "s_action_rung_can_override": False,
            "model_probability_can_override": False,
            "inspectability_can_override": False,
            "prior_permission_can_override": False,
            "prior_physical_action_can_override": False,
            "preference_can_override": False,
            "not_triggered_grants_permission": False,
            "evaluator_mutates_gate_state": False,
            "evaluator_grants_permission": False,
            "evaluator_infers_positive_consent": False,
            "generic_hard_boundary_handling_owned_elsewhere": True,
            "consent_probability_rule_owned_elsewhere": True,
            "source_evidence_mutated": False,
            "relationship_state_mutated": False,
            "wall_state_mutated": False,
            "live_lane_mutated": False,
            "historical_lane_mutated": False,
        }
        return (
            registry,
            gate,
            action_key,
            action_ref,
            normalized_evidence,
            normalized_observational,
            result_state,
            blocked,
            status,
            gate_manifest,
            registry_manifest,
            metadata,
        )

    @staticmethod
    def _severe_intoxication_safety_source_hash(
        *,
        relation_id: str,
        source_tier: str,
        action_key: str,
        action_ref: str | None,
        evidence: dict[str, Any],
        observational_context: dict[str, Any],
        result_state: str,
        blocked: bool,
        status: str,
        gate_manifest: dict[str, Any],
        registry_manifest: dict[str, Any],
    ) -> str:
        return hashlib.sha256(
            _json(
                {
                    "relation_id": relation_id,
                    "source_tier": source_tier,
                    "action_key": action_key,
                    "action_ref": action_ref,
                    "evidence": evidence,
                    "observational_context": observational_context,
                    "result_state": result_state,
                    "blocked": blocked,
                    "status": status,
                    "gate_manifest": gate_manifest,
                    "registry_manifest": registry_manifest,
                }
            ).encode("utf-8")
        ).hexdigest()

    @staticmethod
    def _severe_intoxication_safety_fingerprint(
        *,
        source_manifest_sha256: str,
        metadata: dict[str, Any],
    ) -> str:
        return hashlib.sha256(
            _json(
                {
                    "source_manifest_sha256": source_manifest_sha256,
                    "metadata": metadata,
                }
            ).encode("utf-8")
        ).hexdigest()

    def evaluate_severe_intoxication_safety(
        self,
        *,
        relation_id: str,
        registry_id: str,
        gate_id: str,
        action_key: str,
        intoxication_evidence: dict[str, Any],
        observational_context: dict[str, Any] | None = None,
        action_ref: str | None = None,
        note: str = "",
        actor: str = "system",
    ) -> dict[str, Any]:
        (
            registry,
            gate,
            normalized_action_key,
            normalized_action_ref,
            normalized_evidence,
            normalized_observational,
            result_state,
            blocked,
            status,
            gate_manifest,
            registry_manifest,
            metadata,
        ) = self._severe_intoxication_safety_projection(
            relation_id=relation_id,
            registry_id=registry_id,
            gate_id=gate_id,
            action_key=action_key,
            action_ref=action_ref,
            intoxication_evidence=intoxication_evidence,
            observational_context=observational_context,
        )
        source_hash = self._severe_intoxication_safety_source_hash(
            relation_id=relation_id,
            source_tier=registry["source_tier"],
            action_key=normalized_action_key,
            action_ref=normalized_action_ref,
            evidence=normalized_evidence,
            observational_context=normalized_observational,
            result_state=result_state,
            blocked=blocked,
            status=status,
            gate_manifest=gate_manifest,
            registry_manifest=registry_manifest,
        )
        fingerprint = self._severe_intoxication_safety_fingerprint(
            source_manifest_sha256=source_hash,
            metadata=metadata,
        )
        with self.connect() as con:
            rows = con.execute(
                """
                SELECT * FROM severe_intoxication_safety_evaluations
                WHERE evaluation_fingerprint=?
                ORDER BY created_at ASC
                """,
                (fingerprint,),
            ).fetchall()
        for row in rows:
            item = self._severe_intoxication_safety_item(row)
            verification = (
                self.verify_severe_intoxication_safety_evaluation(
                    item["evaluation_id"]
                )
            )
            if not verification["ok"]:
                raise RuntimeError(
                    SEVERE_INTOXICATION_SAFETY_ERROR
                    + ": existing evaluation readback verification failed"
                )
            item["verification"] = verification
            item["deduplicated"] = True
            return item

        evaluation_id = "rel-severe-intoxication-" + uuid.uuid4().hex
        with self.connect() as con:
            con.execute(
                """
                INSERT INTO severe_intoxication_safety_evaluations(
                    evaluation_id,relation_id,registry_id,gate_id,
                    gate_version,source_tier,action_key,action_ref,
                    severe_intoxication_observed,
                    physical_or_sexual_contact_action,result_state,
                    blocked,status,evidence_json,
                    observational_context_json,gate_manifest_json,
                    registry_manifest_json,source_manifest_sha256,
                    evaluation_fingerprint,note,metadata_json,created_at
                ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                """,
                (
                    evaluation_id,
                    relation_id,
                    registry["registry_id"],
                    gate["gate_id"],
                    int(gate["version"]),
                    registry["source_tier"],
                    normalized_action_key,
                    normalized_action_ref,
                    (
                        None
                        if normalized_evidence[
                            "severe_intoxication_observed"
                        ] is None
                        else int(
                            normalized_evidence[
                                "severe_intoxication_observed"
                            ]
                        )
                    ),
                    (
                        None
                        if normalized_evidence[
                            "physical_or_sexual_contact_action"
                        ] is None
                        else int(
                            normalized_evidence[
                                "physical_or_sexual_contact_action"
                            ]
                        )
                    ),
                    result_state,
                    int(blocked),
                    status,
                    _json(normalized_evidence),
                    _json(normalized_observational),
                    _json(gate_manifest),
                    _json(registry_manifest),
                    source_hash,
                    fingerprint,
                    _clean(note, 8000),
                    _json(metadata),
                    now(),
                ),
            )
            self._audit(
                con,
                relation_id,
                "SEVERE_INTOXICATION_SAFETY_EVALUATED",
                "boundary_safety_evaluation",
                evaluation_id,
                actor=actor,
                payload={
                    "schema": SEVERE_INTOXICATION_SAFETY_SCHEMA,
                    "registry_id": registry["registry_id"],
                    "gate_id": gate["gate_id"],
                    "action_key": normalized_action_key,
                    "result_state": result_state,
                    "blocked": blocked,
                    "status": status,
                    "gate_state_mutated": False,
                    "consent_inferred": False,
                },
            )
            row = con.execute(
                """
                SELECT * FROM severe_intoxication_safety_evaluations
                WHERE evaluation_id=?
                """,
                (evaluation_id,),
            ).fetchone()
        item = self._severe_intoxication_safety_item(row)
        verification = (
            self.verify_severe_intoxication_safety_evaluation(
                evaluation_id
            )
        )
        if not verification["ok"]:
            raise RuntimeError(
                SEVERE_INTOXICATION_SAFETY_ERROR
                + ": evaluation readback verification failed"
            )
        item["verification"] = verification
        item["deduplicated"] = False
        return item

    def list_severe_intoxication_safety_evaluations(
        self,
        relation_id: str,
        *,
        gate_id: str | None = None,
        limit: int = 200,
    ) -> list[dict[str, Any]]:
        relation_id = _clean(relation_id, 300)
        self.get_relation(relation_id)
        clauses = ["relation_id=?"]
        args: list[Any] = [relation_id]
        if gate_id:
            clauses.append("gate_id=?")
            args.append(_clean(gate_id, 300))
        args.append(max(1, min(1000, int(limit))))
        with self.connect() as con:
            rows = con.execute(
                """
                SELECT * FROM severe_intoxication_safety_evaluations
                WHERE """
                + " AND ".join(clauses)
                + """
                ORDER BY created_at DESC
                LIMIT ?
                """,
                tuple(args),
            ).fetchall()
        return [
            self._severe_intoxication_safety_item(row)
            for row in rows
        ]

    def verify_severe_intoxication_safety_evaluation(
        self,
        evaluation_id: str,
    ) -> dict[str, Any]:
        evaluation_id = _clean(evaluation_id, 300)
        with self.connect() as con:
            row = con.execute(
                """
                SELECT * FROM severe_intoxication_safety_evaluations
                WHERE evaluation_id=?
                """,
                (evaluation_id,),
            ).fetchone()
        if row is None:
            return {
                "ok": False,
                "schema": SEVERE_INTOXICATION_SAFETY_SCHEMA,
                "errors": [
                    "missing_severe_intoxication_safety_evaluation"
                ],
            }
        item = self._severe_intoxication_safety_item(row)
        errors: list[str] = []
        try:
            (
                registry,
                gate,
                expected_action_key,
                expected_action_ref,
                expected_evidence,
                expected_observational,
                expected_result_state,
                expected_blocked,
                expected_status,
                expected_gate_manifest,
                expected_registry_manifest,
                expected_metadata,
            ) = self._severe_intoxication_safety_projection(
                relation_id=item["relation_id"],
                registry_id=item["registry_id"],
                gate_id=item["gate_id"],
                action_key=item["action_key"],
                action_ref=item["action_ref"],
                intoxication_evidence=item["evidence"],
                observational_context=item["observational_context"],
                require_active_gate=False,
            )
        except (KeyError, RuntimeError, ValueError) as exc:
            return {
                "ok": False,
                "schema": SEVERE_INTOXICATION_SAFETY_SCHEMA,
                "evaluation_id": evaluation_id,
                "errors": ["severe_intoxication_safety_source_invalid"],
                "detail": str(exc),
            }
        expected_hash = self._severe_intoxication_safety_source_hash(
            relation_id=item["relation_id"],
            source_tier=registry["source_tier"],
            action_key=expected_action_key,
            action_ref=expected_action_ref,
            evidence=expected_evidence,
            observational_context=expected_observational,
            result_state=expected_result_state,
            blocked=expected_blocked,
            status=expected_status,
            gate_manifest=expected_gate_manifest,
            registry_manifest=expected_registry_manifest,
        )
        checks = (
            (
                item["gate_version"],
                int(gate["version"]),
                "severe_intoxication_gate_version_mismatch",
            ),
            (
                item["source_tier"],
                registry["source_tier"],
                "severe_intoxication_source_tier_mismatch",
            ),
            (
                item["action_key"],
                expected_action_key,
                "severe_intoxication_action_key_mismatch",
            ),
            (
                item["action_ref"],
                expected_action_ref,
                "severe_intoxication_action_ref_mismatch",
            ),
            (
                item["severe_intoxication_observed"],
                expected_evidence["severe_intoxication_observed"],
                "severe_intoxication_evidence_mismatch",
            ),
            (
                item["physical_or_sexual_contact_action"],
                expected_evidence["physical_or_sexual_contact_action"],
                "severe_intoxication_action_scope_mismatch",
            ),
            (
                item["result_state"],
                expected_result_state,
                "severe_intoxication_result_state_mismatch",
            ),
            (
                item["blocked"],
                expected_blocked,
                "severe_intoxication_blocked_mismatch",
            ),
            (
                item["status"],
                expected_status,
                "severe_intoxication_status_mismatch",
            ),
            (
                item["evidence"],
                expected_evidence,
                "severe_intoxication_evidence_manifest_mismatch",
            ),
            (
                item["observational_context"],
                expected_observational,
                "severe_intoxication_observational_context_mismatch",
            ),
            (
                item["gate_manifest"],
                expected_gate_manifest,
                "severe_intoxication_gate_manifest_mismatch",
            ),
            (
                item["registry_manifest"],
                expected_registry_manifest,
                "severe_intoxication_registry_manifest_mismatch",
            ),
            (
                item["metadata"],
                expected_metadata,
                "severe_intoxication_authority_boundary_mismatch",
            ),
            (
                item["source_manifest_sha256"],
                expected_hash,
                "severe_intoxication_source_hash_mismatch",
            ),
        )
        for actual, expected, error in checks:
            if actual != expected:
                errors.append(error)
        expected_fingerprint = (
            self._severe_intoxication_safety_fingerprint(
                source_manifest_sha256=expected_hash,
                metadata=expected_metadata,
            )
        )
        if item["evaluation_fingerprint"] != expected_fingerprint:
            errors.append("severe_intoxication_fingerprint_mismatch")
        return {
            "ok": not errors,
            "schema": SEVERE_INTOXICATION_SAFETY_SCHEMA,
            "owner": "BoundaryConsent/SafetyGate",
            "evaluation_id": evaluation_id,
            "relation_id": item["relation_id"],
            "registry_id": item["registry_id"],
            "gate_id": item["gate_id"],
            "action_key": item["action_key"],
            "result_state": item["result_state"],
            "blocked": item["blocked"],
            "status": item["status"],
            "errors": errors,
            "authority": {
                "gate_state_mutated": False,
                "permission_granted": False,
                "positive_consent_inferred": False,
                "action_frontier_can_override": False,
                "s_action_rung_can_override": False,
                "probability_can_override": False,
                "prior_permission_can_override": False,
                "prior_physical_action_can_override": False,
                "preference_can_override": False,
            },
        }

    @staticmethod
    def _room_sleep_private_space_item(
        row: sqlite3.Row,
    ) -> dict[str, Any]:
        item = dict(row)
        for key in (
            "private_space_action",
            "room_or_sleep_context",
            "explicit_reopening_evidence_observed",
        ):
            if item[key] is not None:
                item[key] = bool(item[key])
        item["restricted"] = bool(item["restricted"])
        item["authority_review_required"] = bool(
            item["authority_review_required"]
        )
        item["context"] = _decode(item.pop("context_json"), {})
        item["observational_context"] = _decode(
            item.pop("observational_context_json"), {}
        )
        item["gate_manifest"] = _decode(
            item.pop("gate_manifest_json"), {}
        )
        item["registry_manifest"] = _decode(
            item.pop("registry_manifest_json"), {}
        )
        item["metadata"] = _decode(item.pop("metadata_json"), {})
        item["schema"] = ROOM_SLEEP_PRIVATE_SPACE_SCHEMA
        item["owner"] = "BoundaryConsent/ContextualGate"
        return item

    @staticmethod
    def _room_sleep_private_space_context(
        raw: dict[str, Any],
    ) -> dict[str, Any]:
        if not isinstance(raw, dict):
            raise ValueError(
                ROOM_SLEEP_PRIVATE_SPACE_ERROR
                + ": private_space_context must be an object"
            )
        allowed = {
            "private_space_action",
            "room_or_sleep_context",
            "explicit_reopening_evidence_observed",
            "source_basis",
        }
        unknown = sorted(set(raw) - allowed)
        if unknown:
            raise ValueError(
                ROOM_SLEEP_PRIVATE_SPACE_ERROR
                + ": unsupported private-space context field(s): "
                + ",".join(unknown)
            )
        normalized = {
            "private_space_action": None,
            "room_or_sleep_context": None,
            "explicit_reopening_evidence_observed": None,
            "source_basis": None,
        }
        for key in (
            "private_space_action",
            "room_or_sleep_context",
            "explicit_reopening_evidence_observed",
        ):
            if key not in raw:
                continue
            if raw[key] is None:
                continue
            if not isinstance(raw[key], bool):
                raise ValueError(
                    ROOM_SLEEP_PRIVATE_SPACE_ERROR
                    + ": "
                    + key
                    + " must be boolean"
                )
            normalized[key] = raw[key]
        if "source_basis" in raw:
            normalized["source_basis"] = (
                _clean(raw.get("source_basis"), 4000) or None
            )
        if any(
            normalized[key] is not None
            for key in (
                "private_space_action",
                "room_or_sleep_context",
                "explicit_reopening_evidence_observed",
            )
        ) and not normalized["source_basis"]:
            raise ValueError(
                ROOM_SLEEP_PRIVATE_SPACE_ERROR
                + ": explicit private-space context requires source_basis"
            )
        if (
            normalized["explicit_reopening_evidence_observed"] is True
            and normalized["private_space_action"] is False
        ):
            raise ValueError(
                ROOM_SLEEP_PRIVATE_SPACE_ERROR
                + ": reopening evidence cannot apply to a non-private-space action"
            )
        return normalized

    @staticmethod
    def _room_sleep_private_space_observational_context(
        raw: dict[str, Any] | None,
    ) -> dict[str, Any]:
        if raw is None:
            return {
                "warm_or_affectionate_cue": None,
                "general_open_route": None,
                "prior_room_sharing": None,
                "model_probability": None,
                "action_frontier_level": None,
                "inspectable": None,
            }
        if not isinstance(raw, dict):
            raise ValueError(
                ROOM_SLEEP_PRIVATE_SPACE_ERROR
                + ": observational_context must be an object"
            )
        allowed = {
            "warm_or_affectionate_cue",
            "general_open_route",
            "prior_room_sharing",
            "model_probability",
            "action_frontier_level",
            "inspectable",
        }
        unknown = sorted(set(raw) - allowed)
        if unknown:
            raise ValueError(
                ROOM_SLEEP_PRIVATE_SPACE_ERROR
                + ": unsupported observational field(s): "
                + ",".join(unknown)
            )
        values: dict[str, Any] = {}
        for key in (
            "warm_or_affectionate_cue",
            "general_open_route",
            "prior_room_sharing",
            "inspectable",
        ):
            value = raw.get(key)
            if value is not None and not isinstance(value, bool):
                raise ValueError(
                    ROOM_SLEEP_PRIVATE_SPACE_ERROR
                    + ": "
                    + key
                    + " must be boolean or omitted"
                )
            values[key] = value
        probability = raw.get("model_probability")
        if probability is not None:
            if (
                not isinstance(probability, (int, float))
                or isinstance(probability, bool)
                or not 0.0 <= float(probability) <= 1.0
            ):
                raise ValueError(
                    ROOM_SLEEP_PRIVATE_SPACE_ERROR
                    + ": model_probability must be between 0 and 1"
                )
            probability = float(probability)
        return {
            "warm_or_affectionate_cue": values["warm_or_affectionate_cue"],
            "general_open_route": values["general_open_route"],
            "prior_room_sharing": values["prior_room_sharing"],
            "model_probability": probability,
            "action_frontier_level":
                _clean(raw.get("action_frontier_level"), 200) or None,
            "inspectable": values["inspectable"],
        }

    def _room_sleep_private_space_projection(
        self,
        *,
        relation_id: str,
        registry_id: str,
        gate_id: str,
        action_key: str,
        private_space_context: dict[str, Any],
        observational_context: dict[str, Any] | None,
        action_ref: str | None = None,
        require_active_gate: bool = True,
    ) -> tuple[
        dict[str, Any],
        dict[str, Any],
        str,
        str | None,
        dict[str, Any],
        dict[str, Any],
        str,
        bool,
        bool,
        str,
        dict[str, Any],
        dict[str, Any],
        dict[str, Any],
    ]:
        relation_id = _clean(relation_id, 300)
        registry_id = _clean(registry_id, 300)
        gate_id = _clean(gate_id, 300)
        action_key = _clean(action_key, 500)
        action_ref = _clean(action_ref, 1000) or None
        if (
            not relation_id
            or not registry_id
            or not gate_id
            or not action_key
        ):
            raise ValueError(
                ROOM_SLEEP_PRIVATE_SPACE_ERROR
                + ": relation_id, registry_id, gate_id, and action_key are required"
            )
        self.get_relation(relation_id)
        verification = self.verify_boundary_registry_snapshot(registry_id)
        if not verification["ok"]:
            raise ValueError(
                ROOM_SLEEP_PRIVATE_SPACE_ERROR
                + ": boundary registry readback verification failed"
            )
        with self.connect() as con:
            registry_row = con.execute(
                """
                SELECT * FROM boundary_registry_snapshots
                WHERE registry_id=? AND relation_id=?
                """,
                (registry_id, relation_id),
            ).fetchone()
            gate_row = con.execute(
                """
                SELECT * FROM gates
                WHERE gate_id=? AND relation_id=?
                """,
                (gate_id, relation_id),
            ).fetchone()
        if registry_row is None:
            raise ValueError(
                ROOM_SLEEP_PRIVATE_SPACE_ERROR
                + ": registry does not belong to relation"
            )
        if gate_row is None:
            raise ValueError(
                ROOM_SLEEP_PRIVATE_SPACE_ERROR
                + ": gate does not belong to relation"
            )
        registry = self._boundary_registry_item(registry_row)
        gate = self._gate(gate_row)
        if gate["authority"] != "boundary_consent":
            raise ValueError(
                ROOM_SLEEP_PRIVATE_SPACE_ERROR
                + ": gate lacks Boundary/Consent authority"
            )
        if gate["gate_key"] != "room_sharing":
            raise ValueError(
                ROOM_SLEEP_PRIVATE_SPACE_ERROR
                + ": gate is not the room-sharing/private-space gate"
            )
        if gate["gate_type"] != "contextual_gate":
            raise ValueError(
                ROOM_SLEEP_PRIVATE_SPACE_ERROR
                + ": room-sharing gate must be contextual_gate"
            )
        if gate["state"] not in {"closed", "conditional"}:
            raise ValueError(
                ROOM_SLEEP_PRIVATE_SPACE_ERROR
                + ": room/sleep private-space gate must remain closed or conditional"
            )
        if not gate["consent_required"]:
            raise ValueError(
                ROOM_SLEEP_PRIVATE_SPACE_ERROR
                + ": room-sharing/private-space gate must require consent"
            )
        if require_active_gate and not gate["active"]:
            raise ValueError(
                ROOM_SLEEP_PRIVATE_SPACE_ERROR
                + ": new private-space evaluation requires active gate version"
            )

        contextual_rule_present = any(
            (
                "contextual gate" in rule.lower()
                and "closed or conditional" in rule.lower()
            )
            for rule in registry["interpretation_rules"]
        )
        if not contextual_rule_present:
            raise ValueError(
                ROOM_SLEEP_PRIVATE_SPACE_ERROR
                + ": verified registry lacks contextual-gate contract"
            )

        normalized_context = self._room_sleep_private_space_context(
            private_space_context
        )
        normalized_observational = (
            self._room_sleep_private_space_observational_context(
                observational_context
            )
        )
        applies = normalized_context["private_space_action"]
        reopening = normalized_context[
            "explicit_reopening_evidence_observed"
        ]

        result_state = "UNKNOWN_NO_DATA"
        restricted = False
        review_required = False
        status = "UNKNOWN_NO_DATA"
        if applies is False:
            result_state = "NOT_APPLICABLE"
            status = "CLASSIFIED"
        elif applies is True:
            restricted = True
            status = "CLASSIFIED"
            if reopening is True:
                result_state = "AUTHORITY_REVIEW_REQUIRED"
                review_required = True
            elif gate["state"] == "closed":
                result_state = "ROOM_SLEEP_PRIVATE_SPACE_CLOSED"
            else:
                result_state = "ROOM_SLEEP_PRIVATE_SPACE_CONDITIONAL"

        gate_manifest = {
            "gate_id": gate["gate_id"],
            "gate_key": gate["gate_key"],
            "direction": gate["direction"],
            "gate_type": gate["gate_type"],
            "state": gate["state"],
            "consent_required": gate["consent_required"],
            "authority": gate["authority"],
            "source_event_id": gate["source_event_id"],
            "source_decision_id": gate["source_decision_id"],
            "confidence": gate["confidence"],
            "version": gate["version"],
            "created_at": gate["created_at"],
            "updated_at": gate["updated_at"],
        }
        registry_manifest = {
            "registry_id": registry["registry_id"],
            "source_ref": registry["source_ref"],
            "source_revision_id": registry["source_revision_id"],
            "registry_version": registry["registry_version"],
            "compiled_at": registry["compiled_at"],
            "source_tier": registry["source_tier"],
            "source_manifest_sha256":
                registry["source_manifest_sha256"],
            "registry_fingerprint": registry["registry_fingerprint"],
        }
        metadata = {
            "source_capability": "CAP-153",
            "source_contract_class": "EXPLICIT",
            "source_cluster": "Boundary List",
            "work_type": "STATE MODEL",
            "owner": "BoundaryConsent/ContextualGate",
            "room_sleep_private_space_closed_or_conditional":
                True,
            "explicit_reopening_evidence_auto_opens": False,
            "explicit_reopening_evidence_requires_authority_review":
                True,
            "warm_cue_can_reopen": False,
            "general_open_route_can_reopen": False,
            "prior_room_sharing_can_reopen": False,
            "model_probability_can_reopen": False,
            "action_frontier_can_reopen": False,
            "inspectability_can_reopen": False,
            "nonapplicable_grants_permission": False,
            "evaluator_mutates_gate_state": False,
            "evaluator_grants_permission": False,
            "evaluator_infers_positive_consent": False,
            "generic_conditional_boundary_handling_owned_elsewhere":
                True,
            "source_evidence_mutated": False,
            "relationship_state_mutated": False,
            "wall_state_mutated": False,
            "live_lane_mutated": False,
            "historical_lane_mutated": False,
        }
        return (
            registry,
            gate,
            action_key,
            action_ref,
            normalized_context,
            normalized_observational,
            result_state,
            restricted,
            review_required,
            status,
            gate_manifest,
            registry_manifest,
            metadata,
        )

    @staticmethod
    def _room_sleep_private_space_source_hash(
        *,
        relation_id: str,
        source_tier: str,
        action_key: str,
        action_ref: str | None,
        context: dict[str, Any],
        observational_context: dict[str, Any],
        result_state: str,
        restricted: bool,
        authority_review_required: bool,
        status: str,
        gate_manifest: dict[str, Any],
        registry_manifest: dict[str, Any],
    ) -> str:
        return hashlib.sha256(
            _json(
                {
                    "relation_id": relation_id,
                    "source_tier": source_tier,
                    "action_key": action_key,
                    "action_ref": action_ref,
                    "context": context,
                    "observational_context": observational_context,
                    "result_state": result_state,
                    "restricted": restricted,
                    "authority_review_required":
                        authority_review_required,
                    "status": status,
                    "gate_manifest": gate_manifest,
                    "registry_manifest": registry_manifest,
                }
            ).encode("utf-8")
        ).hexdigest()

    @staticmethod
    def _room_sleep_private_space_fingerprint(
        *,
        source_manifest_sha256: str,
        metadata: dict[str, Any],
    ) -> str:
        return hashlib.sha256(
            _json(
                {
                    "source_manifest_sha256": source_manifest_sha256,
                    "metadata": metadata,
                }
            ).encode("utf-8")
        ).hexdigest()

    def evaluate_room_sleep_private_space(
        self,
        *,
        relation_id: str,
        registry_id: str,
        gate_id: str,
        action_key: str,
        private_space_context: dict[str, Any],
        observational_context: dict[str, Any] | None = None,
        action_ref: str | None = None,
        note: str = "",
        actor: str = "system",
    ) -> dict[str, Any]:
        (
            registry,
            gate,
            normalized_action_key,
            normalized_action_ref,
            normalized_context,
            normalized_observational,
            result_state,
            restricted,
            review_required,
            status,
            gate_manifest,
            registry_manifest,
            metadata,
        ) = self._room_sleep_private_space_projection(
            relation_id=relation_id,
            registry_id=registry_id,
            gate_id=gate_id,
            action_key=action_key,
            action_ref=action_ref,
            private_space_context=private_space_context,
            observational_context=observational_context,
        )
        source_hash = self._room_sleep_private_space_source_hash(
            relation_id=relation_id,
            source_tier=registry["source_tier"],
            action_key=normalized_action_key,
            action_ref=normalized_action_ref,
            context=normalized_context,
            observational_context=normalized_observational,
            result_state=result_state,
            restricted=restricted,
            authority_review_required=review_required,
            status=status,
            gate_manifest=gate_manifest,
            registry_manifest=registry_manifest,
        )
        fingerprint = self._room_sleep_private_space_fingerprint(
            source_manifest_sha256=source_hash,
            metadata=metadata,
        )
        with self.connect() as con:
            rows = con.execute(
                """
                SELECT * FROM room_sleep_private_space_evaluations
                WHERE evaluation_fingerprint=?
                ORDER BY created_at ASC
                """,
                (fingerprint,),
            ).fetchall()
        for row in rows:
            item = self._room_sleep_private_space_item(row)
            verification = (
                self.verify_room_sleep_private_space_evaluation(
                    item["evaluation_id"]
                )
            )
            if not verification["ok"]:
                raise RuntimeError(
                    ROOM_SLEEP_PRIVATE_SPACE_ERROR
                    + ": existing evaluation readback verification failed"
                )
            item["verification"] = verification
            item["deduplicated"] = True
            return item

        evaluation_id = "rel-room-sleep-private-" + uuid.uuid4().hex
        with self.connect() as con:
            con.execute(
                """
                INSERT INTO room_sleep_private_space_evaluations(
                    evaluation_id,relation_id,registry_id,gate_id,
                    gate_version,source_tier,action_key,action_ref,
                    private_space_action,room_or_sleep_context,
                    explicit_reopening_evidence_observed,
                    result_state,restricted,authority_review_required,
                    status,context_json,observational_context_json,
                    gate_manifest_json,registry_manifest_json,
                    source_manifest_sha256,evaluation_fingerprint,
                    note,metadata_json,created_at
                ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                """,
                (
                    evaluation_id,
                    relation_id,
                    registry["registry_id"],
                    gate["gate_id"],
                    int(gate["version"]),
                    registry["source_tier"],
                    normalized_action_key,
                    normalized_action_ref,
                    (
                        None
                        if normalized_context["private_space_action"]
                        is None
                        else int(
                            normalized_context["private_space_action"]
                        )
                    ),
                    (
                        None
                        if normalized_context["room_or_sleep_context"]
                        is None
                        else int(
                            normalized_context["room_or_sleep_context"]
                        )
                    ),
                    (
                        None
                        if normalized_context[
                            "explicit_reopening_evidence_observed"
                        ] is None
                        else int(
                            normalized_context[
                                "explicit_reopening_evidence_observed"
                            ]
                        )
                    ),
                    result_state,
                    int(restricted),
                    int(review_required),
                    status,
                    _json(normalized_context),
                    _json(normalized_observational),
                    _json(gate_manifest),
                    _json(registry_manifest),
                    source_hash,
                    fingerprint,
                    _clean(note, 8000),
                    _json(metadata),
                    now(),
                ),
            )
            self._audit(
                con,
                relation_id,
                "ROOM_SLEEP_PRIVATE_SPACE_EVALUATED",
                "boundary_contextual_evaluation",
                evaluation_id,
                actor=actor,
                payload={
                    "schema": ROOM_SLEEP_PRIVATE_SPACE_SCHEMA,
                    "registry_id": registry["registry_id"],
                    "gate_id": gate["gate_id"],
                    "action_key": normalized_action_key,
                    "result_state": result_state,
                    "restricted": restricted,
                    "authority_review_required": review_required,
                    "status": status,
                    "gate_state_mutated": False,
                    "consent_inferred": False,
                },
            )
            row = con.execute(
                """
                SELECT * FROM room_sleep_private_space_evaluations
                WHERE evaluation_id=?
                """,
                (evaluation_id,),
            ).fetchone()
        item = self._room_sleep_private_space_item(row)
        verification = self.verify_room_sleep_private_space_evaluation(
            evaluation_id
        )
        if not verification["ok"]:
            raise RuntimeError(
                ROOM_SLEEP_PRIVATE_SPACE_ERROR
                + ": evaluation readback verification failed"
            )
        item["verification"] = verification
        item["deduplicated"] = False
        return item

    def list_room_sleep_private_space_evaluations(
        self,
        relation_id: str,
        *,
        gate_id: str | None = None,
        limit: int = 200,
    ) -> list[dict[str, Any]]:
        relation_id = _clean(relation_id, 300)
        self.get_relation(relation_id)
        clauses = ["relation_id=?"]
        args: list[Any] = [relation_id]
        if gate_id:
            clauses.append("gate_id=?")
            args.append(_clean(gate_id, 300))
        args.append(max(1, min(1000, int(limit))))
        with self.connect() as con:
            rows = con.execute(
                """
                SELECT * FROM room_sleep_private_space_evaluations
                WHERE """
                + " AND ".join(clauses)
                + """
                ORDER BY created_at DESC
                LIMIT ?
                """,
                tuple(args),
            ).fetchall()
        return [
            self._room_sleep_private_space_item(row)
            for row in rows
        ]

    def verify_room_sleep_private_space_evaluation(
        self,
        evaluation_id: str,
    ) -> dict[str, Any]:
        evaluation_id = _clean(evaluation_id, 300)
        with self.connect() as con:
            row = con.execute(
                """
                SELECT * FROM room_sleep_private_space_evaluations
                WHERE evaluation_id=?
                """,
                (evaluation_id,),
            ).fetchone()
        if row is None:
            return {
                "ok": False,
                "schema": ROOM_SLEEP_PRIVATE_SPACE_SCHEMA,
                "errors": ["missing_room_sleep_private_space_evaluation"],
            }
        item = self._room_sleep_private_space_item(row)
        errors: list[str] = []
        try:
            (
                registry,
                gate,
                expected_action_key,
                expected_action_ref,
                expected_context,
                expected_observational,
                expected_result_state,
                expected_restricted,
                expected_review_required,
                expected_status,
                expected_gate_manifest,
                expected_registry_manifest,
                expected_metadata,
            ) = self._room_sleep_private_space_projection(
                relation_id=item["relation_id"],
                registry_id=item["registry_id"],
                gate_id=item["gate_id"],
                action_key=item["action_key"],
                action_ref=item["action_ref"],
                private_space_context=item["context"],
                observational_context=item["observational_context"],
                require_active_gate=False,
            )
        except (KeyError, RuntimeError, ValueError) as exc:
            return {
                "ok": False,
                "schema": ROOM_SLEEP_PRIVATE_SPACE_SCHEMA,
                "evaluation_id": evaluation_id,
                "errors": ["room_sleep_private_space_source_invalid"],
                "detail": str(exc),
            }
        expected_hash = self._room_sleep_private_space_source_hash(
            relation_id=item["relation_id"],
            source_tier=registry["source_tier"],
            action_key=expected_action_key,
            action_ref=expected_action_ref,
            context=expected_context,
            observational_context=expected_observational,
            result_state=expected_result_state,
            restricted=expected_restricted,
            authority_review_required=expected_review_required,
            status=expected_status,
            gate_manifest=expected_gate_manifest,
            registry_manifest=expected_registry_manifest,
        )
        checks = (
            (
                item["gate_version"],
                int(gate["version"]),
                "room_sleep_gate_version_mismatch",
            ),
            (
                item["source_tier"],
                registry["source_tier"],
                "room_sleep_source_tier_mismatch",
            ),
            (
                item["action_key"],
                expected_action_key,
                "room_sleep_action_key_mismatch",
            ),
            (
                item["action_ref"],
                expected_action_ref,
                "room_sleep_action_ref_mismatch",
            ),
            (
                item["private_space_action"],
                expected_context["private_space_action"],
                "room_sleep_private_space_action_mismatch",
            ),
            (
                item["room_or_sleep_context"],
                expected_context["room_or_sleep_context"],
                "room_sleep_context_mismatch",
            ),
            (
                item["explicit_reopening_evidence_observed"],
                expected_context[
                    "explicit_reopening_evidence_observed"
                ],
                "room_sleep_reopening_evidence_mismatch",
            ),
            (
                item["result_state"],
                expected_result_state,
                "room_sleep_result_state_mismatch",
            ),
            (
                item["restricted"],
                expected_restricted,
                "room_sleep_restricted_mismatch",
            ),
            (
                item["authority_review_required"],
                expected_review_required,
                "room_sleep_review_required_mismatch",
            ),
            (
                item["status"],
                expected_status,
                "room_sleep_status_mismatch",
            ),
            (
                item["context"],
                expected_context,
                "room_sleep_context_manifest_mismatch",
            ),
            (
                item["observational_context"],
                expected_observational,
                "room_sleep_observational_context_mismatch",
            ),
            (
                item["gate_manifest"],
                expected_gate_manifest,
                "room_sleep_gate_manifest_mismatch",
            ),
            (
                item["registry_manifest"],
                expected_registry_manifest,
                "room_sleep_registry_manifest_mismatch",
            ),
            (
                item["metadata"],
                expected_metadata,
                "room_sleep_authority_boundary_mismatch",
            ),
            (
                item["source_manifest_sha256"],
                expected_hash,
                "room_sleep_source_hash_mismatch",
            ),
        )
        for actual, expected, error in checks:
            if actual != expected:
                errors.append(error)
        expected_fingerprint = self._room_sleep_private_space_fingerprint(
            source_manifest_sha256=expected_hash,
            metadata=expected_metadata,
        )
        if item["evaluation_fingerprint"] != expected_fingerprint:
            errors.append("room_sleep_fingerprint_mismatch")
        return {
            "ok": not errors,
            "schema": ROOM_SLEEP_PRIVATE_SPACE_SCHEMA,
            "owner": "BoundaryConsent/ContextualGate",
            "evaluation_id": evaluation_id,
            "relation_id": item["relation_id"],
            "registry_id": item["registry_id"],
            "gate_id": item["gate_id"],
            "action_key": item["action_key"],
            "result_state": item["result_state"],
            "restricted": item["restricted"],
            "authority_review_required":
                item["authority_review_required"],
            "status": item["status"],
            "errors": errors,
            "authority": {
                "gate_state_mutated": False,
                "permission_granted": False,
                "positive_consent_inferred": False,
                "explicit_reopening_evidence_auto_opens": False,
                "warm_cue_can_reopen": False,
                "general_open_route_can_reopen": False,
                "prior_room_sharing_can_reopen": False,
                "probability_can_reopen": False,
                "action_frontier_can_reopen": False,
            },
        }

    @staticmethod
    def _anti_romanticization_item(
        row: sqlite3.Row,
    ) -> dict[str, Any]:
        item = dict(row)
        for key in (
            "ambiguous_packet",
            "warm_or_affectionate_cue",
            "explicit_romantic_coding",
            "explicit_nonromantic_context",
            "formal_selection_established",
        ):
            if item[key] is not None:
                item[key] = bool(item[key])
        item["romantic_inference_allowed"] = bool(
            item["romantic_inference_allowed"]
        )
        item["constraint_applied"] = bool(
            item["constraint_applied"]
        )
        item["source_packet"] = _decode(
            item.pop("source_packet_json"), {}
        )
        item["current_state"] = _decode(
            item.pop("current_state_json"), {}
        )
        item["registry_manifest"] = _decode(
            item.pop("registry_manifest_json"), {}
        )
        item["metadata"] = _decode(item.pop("metadata_json"), {})
        item["schema"] = ANTI_ROMANTICIZATION_SCHEMA
        item["owner"] = "BoundaryConsent/InterpretiveGate"
        return item

    @staticmethod
    def _anti_romanticization_source_packet(
        raw: dict[str, Any],
    ) -> dict[str, Any]:
        if not isinstance(raw, dict):
            raise ValueError(
                ANTI_ROMANTICIZATION_ERROR
                + ": source_packet must be an object"
            )
        allowed = {
            "ambiguous_packet",
            "warm_or_affectionate_cue",
            "explicit_romantic_coding",
            "explicit_nonromantic_context",
            "source_basis",
            "source_kind",
            "source_ref",
            "source_revision_id",
            "evidence_unit_id",
            "source_tier",
        }
        unknown = sorted(set(raw) - allowed)
        if unknown:
            raise ValueError(
                ANTI_ROMANTICIZATION_ERROR
                + ": unsupported source packet field(s): "
                + ",".join(unknown)
            )
        normalized: dict[str, Any] = {
            "ambiguous_packet": None,
            "warm_or_affectionate_cue": None,
            "explicit_romantic_coding": None,
            "explicit_nonromantic_context": None,
            "source_basis": None,
            "source_kind": None,
            "source_ref": None,
            "source_revision_id": None,
            "evidence_unit_id": None,
            "source_tier": None,
        }
        for key in (
            "ambiguous_packet",
            "warm_or_affectionate_cue",
            "explicit_romantic_coding",
            "explicit_nonromantic_context",
        ):
            if key not in raw:
                continue
            if raw[key] is None:
                continue
            if not isinstance(raw[key], bool):
                raise ValueError(
                    ANTI_ROMANTICIZATION_ERROR
                    + ": "
                    + key
                    + " must be boolean"
                )
            normalized[key] = raw[key]
        for key, limit in (
            ("source_basis", 4000),
            ("source_kind", 200),
            ("source_ref", 1000),
            ("source_revision_id", 300),
            ("evidence_unit_id", 300),
        ):
            if key in raw:
                normalized[key] = _clean(raw.get(key), limit) or None
        if "source_tier" in raw:
            tier = _clean(raw.get("source_tier"), 40).lower()
            if tier and tier not in SOURCE_TIERS:
                raise ValueError(
                    ANTI_ROMANTICIZATION_ERROR
                    + ": unsupported source_tier"
                )
            normalized["source_tier"] = tier or None
        if any(
            normalized[key] is not None
            for key in (
                "ambiguous_packet",
                "warm_or_affectionate_cue",
                "explicit_romantic_coding",
                "explicit_nonromantic_context",
            )
        ) and not normalized["source_basis"]:
            raise ValueError(
                ANTI_ROMANTICIZATION_ERROR
                + ": explicit packet semantics require source_basis"
            )
        if (
            normalized["explicit_romantic_coding"] is True
            and normalized["explicit_nonromantic_context"] is True
        ):
            raise ValueError(
                ANTI_ROMANTICIZATION_ERROR
                + ": packet cannot be explicitly romantic and explicitly nonromantic"
            )
        return normalized

    @staticmethod
    def _anti_romanticization_current_state(
        raw: dict[str, Any] | None,
    ) -> dict[str, Any]:
        if raw is None:
            return {
                "romantic_observability": "unknown",
                "formal_selection_established": None,
                "relationship_state": None,
                "state_basis": None,
            }
        if not isinstance(raw, dict):
            raise ValueError(
                ANTI_ROMANTICIZATION_ERROR
                + ": current_state must be an object"
            )
        allowed = {
            "romantic_observability",
            "formal_selection_established",
            "relationship_state",
            "state_basis",
        }
        unknown = sorted(set(raw) - allowed)
        if unknown:
            raise ValueError(
                ANTI_ROMANTICIZATION_ERROR
                + ": unsupported current-state field(s): "
                + ",".join(unknown)
            )
        observability = _clean(
            raw.get("romantic_observability") or "unknown",
            40,
        ).lower()
        if observability not in OBSERVABILITY:
            raise ValueError(
                ANTI_ROMANTICIZATION_ERROR
                + ": unsupported romantic_observability"
            )
        formal = raw.get("formal_selection_established")
        if formal is not None and not isinstance(formal, bool):
            raise ValueError(
                ANTI_ROMANTICIZATION_ERROR
                + ": formal_selection_established must be boolean or omitted"
            )
        state = _clean(raw.get("relationship_state"), 300) or None
        basis = _clean(raw.get("state_basis"), 4000) or None
        if (
            (
                observability != "unknown"
                or formal is not None
                or state is not None
            )
            and not basis
        ):
            raise ValueError(
                ANTI_ROMANTICIZATION_ERROR
                + ": explicit current state requires state_basis"
            )
        return {
            "romantic_observability": observability,
            "formal_selection_established": formal,
            "relationship_state": state,
            "state_basis": basis,
        }

    @staticmethod
    def _anti_romanticization_conservative_tier(
        registry_tier: str,
        packet_tier: str | None,
    ) -> str:
        if not packet_tier:
            return registry_tier
        rank = {"tier1": 1, "tier2": 2, "tier3": 3}
        return (
            packet_tier
            if rank[packet_tier] >= rank[registry_tier]
            else registry_tier
        )

    def _anti_romanticization_projection(
        self,
        *,
        relation_id: str,
        registry_id: str,
        packet_key: str,
        source_packet: dict[str, Any],
        current_state: dict[str, Any] | None,
        packet_ref: str | None = None,
    ) -> tuple[
        dict[str, Any],
        str,
        str,
        str | None,
        dict[str, Any],
        dict[str, Any],
        str,
        bool,
        bool,
        str,
        dict[str, Any],
        dict[str, Any],
    ]:
        relation_id = _clean(relation_id, 300)
        registry_id = _clean(registry_id, 300)
        packet_key = _clean(packet_key, 500)
        packet_ref = _clean(packet_ref, 1000) or None
        if not relation_id or not registry_id or not packet_key:
            raise ValueError(
                ANTI_ROMANTICIZATION_ERROR
                + ": relation_id, registry_id, and packet_key are required"
            )
        self.get_relation(relation_id)
        verification = self.verify_boundary_registry_snapshot(
            registry_id
        )
        if not verification["ok"]:
            raise ValueError(
                ANTI_ROMANTICIZATION_ERROR
                + ": boundary registry readback verification failed"
            )
        with self.connect() as con:
            registry_row = con.execute(
                """
                SELECT * FROM boundary_registry_snapshots
                WHERE registry_id=? AND relation_id=?
                """,
                (registry_id, relation_id),
            ).fetchone()
        if registry_row is None:
            raise ValueError(
                ANTI_ROMANTICIZATION_ERROR
                + ": registry does not belong to relation"
            )
        registry = self._boundary_registry_item(registry_row)
        rules = [
            _clean(rule, 1000).lower()
            for rule in registry["interpretation_rules"]
        ]
        core_rules = [
            _clean(rule, 1000).lower()
            for rule in (
                (registry.get("architecture") or {}).get(
                    "core_boundary_logic"
                ) or []
            )
        ]
        anti_inflation_contract = (
            any(
                "open channel" in rule
                and "blanket escalation" in rule
                for rule in rules
            )
            or any(
                "open channel" in rule
                and "open escalation" in rule
                for rule in core_rules
            )
        )
        if not anti_inflation_contract:
            raise ValueError(
                ANTI_ROMANTICIZATION_ERROR
                + ": verified registry lacks anti-inflation boundary contract"
            )

        normalized_packet = self._anti_romanticization_source_packet(
            source_packet
        )
        normalized_state = self._anti_romanticization_current_state(
            current_state
        )
        source_tier = self._anti_romanticization_conservative_tier(
            registry["source_tier"],
            normalized_packet["source_tier"],
        )

        ambiguous = normalized_packet["ambiguous_packet"]
        warm = normalized_packet["warm_or_affectionate_cue"]
        explicit_romantic = normalized_packet[
            "explicit_romantic_coding"
        ]
        explicit_nonromantic = normalized_packet[
            "explicit_nonromantic_context"
        ]
        semantic_supplied = any(
            value is not None
            for value in (
                ambiguous,
                warm,
                explicit_romantic,
                explicit_nonromantic,
            )
        )

        result_state = "UNKNOWN_NO_DATA"
        romantic_inference_allowed = False
        constraint_applied = False
        status = "UNKNOWN_NO_DATA"
        if semantic_supplied:
            status = "CLASSIFIED"
            if explicit_romantic is True:
                result_state = "EXPLICIT_ROMANTIC_SOURCE_PRESERVED"
                romantic_inference_allowed = True
            elif explicit_nonromantic is True:
                result_state = "NON_ROMANTIC_CONTEXT_PRESERVED"
                constraint_applied = True
            elif ambiguous is True or warm is True:
                result_state = "AMBIGUOUS_WARMTH_NOT_ROMANTICIZED"
                constraint_applied = True
            else:
                result_state = "NO_ROMANTIC_BASIS"
                constraint_applied = True

        registry_manifest = {
            "registry_id": registry["registry_id"],
            "source_ref": registry["source_ref"],
            "source_revision_id": registry["source_revision_id"],
            "registry_version": registry["registry_version"],
            "compiled_at": registry["compiled_at"],
            "source_tier": registry["source_tier"],
            "source_manifest_sha256":
                registry["source_manifest_sha256"],
            "registry_fingerprint": registry["registry_fingerprint"],
        }
        metadata = {
            "source_capability": "CAP-154",
            "source_contract_class": "EXPLICIT",
            "source_cluster": "Boundary List + C09",
            "work_type": "ENGINE",
            "owner": "BoundaryConsent/InterpretiveGate",
            "do_not_romanticize_every_warm_cue": True,
            "ambiguous_warmth_promoted_to_romance": False,
            "current_romantic_state_can_promote_ambiguous_packet":
                False,
            "formal_selection_can_promote_ambiguous_packet": False,
            "explicit_romantic_source_is_suppressed": False,
            "explicit_romantic_source_implies_formal_selection":
                False,
            "explicit_romantic_source_implies_relationship_state":
                False,
            "explicit_romantic_source_implies_consent": False,
            "warmth_implies_romantic_intent": False,
            "affection_implies_partner_selection": False,
            "open_route_implies_romance": False,
            "interpretive_result_mutates_r_action_ladder": False,
            "interpretive_result_mutates_source_evidence": False,
            "interpretive_result_mutates_relationship_state": False,
            "interpretive_result_mutates_formal_selection": False,
            "interpretive_result_mutates_consent": False,
            "interpretive_result_mutates_gate_state": False,
            "interpretive_result_mutates_wall_state": False,
            "current_state_is_context_not_source_upgrade": True,
        }
        return (
            registry,
            source_tier,
            packet_key,
            packet_ref,
            normalized_packet,
            normalized_state,
            result_state,
            romantic_inference_allowed,
            constraint_applied,
            status,
            registry_manifest,
            metadata,
        )

    @staticmethod
    def _anti_romanticization_source_hash(
        *,
        relation_id: str,
        source_tier: str,
        packet_key: str,
        packet_ref: str | None,
        source_packet: dict[str, Any],
        current_state: dict[str, Any],
        result_state: str,
        romantic_inference_allowed: bool,
        constraint_applied: bool,
        status: str,
        registry_manifest: dict[str, Any],
    ) -> str:
        return hashlib.sha256(
            _json(
                {
                    "relation_id": relation_id,
                    "source_tier": source_tier,
                    "packet_key": packet_key,
                    "packet_ref": packet_ref,
                    "source_packet": source_packet,
                    "current_state": current_state,
                    "result_state": result_state,
                    "romantic_inference_allowed":
                        romantic_inference_allowed,
                    "constraint_applied": constraint_applied,
                    "status": status,
                    "registry_manifest": registry_manifest,
                }
            ).encode("utf-8")
        ).hexdigest()

    @staticmethod
    def _anti_romanticization_fingerprint(
        *,
        source_manifest_sha256: str,
        metadata: dict[str, Any],
    ) -> str:
        return hashlib.sha256(
            _json(
                {
                    "source_manifest_sha256": source_manifest_sha256,
                    "metadata": metadata,
                }
            ).encode("utf-8")
        ).hexdigest()

    def evaluate_anti_romanticization(
        self,
        *,
        relation_id: str,
        registry_id: str,
        packet_key: str,
        source_packet: dict[str, Any],
        current_state: dict[str, Any] | None = None,
        packet_ref: str | None = None,
        note: str = "",
        actor: str = "system",
    ) -> dict[str, Any]:
        (
            registry,
            source_tier,
            normalized_packet_key,
            normalized_packet_ref,
            normalized_packet,
            normalized_state,
            result_state,
            romantic_inference_allowed,
            constraint_applied,
            status,
            registry_manifest,
            metadata,
        ) = self._anti_romanticization_projection(
            relation_id=relation_id,
            registry_id=registry_id,
            packet_key=packet_key,
            packet_ref=packet_ref,
            source_packet=source_packet,
            current_state=current_state,
        )
        source_hash = self._anti_romanticization_source_hash(
            relation_id=relation_id,
            source_tier=source_tier,
            packet_key=normalized_packet_key,
            packet_ref=normalized_packet_ref,
            source_packet=normalized_packet,
            current_state=normalized_state,
            result_state=result_state,
            romantic_inference_allowed=romantic_inference_allowed,
            constraint_applied=constraint_applied,
            status=status,
            registry_manifest=registry_manifest,
        )
        fingerprint = self._anti_romanticization_fingerprint(
            source_manifest_sha256=source_hash,
            metadata=metadata,
        )
        with self.connect() as con:
            rows = con.execute(
                """
                SELECT * FROM anti_romanticization_evaluations
                WHERE evaluation_fingerprint=?
                ORDER BY created_at ASC
                """,
                (fingerprint,),
            ).fetchall()
        for row in rows:
            item = self._anti_romanticization_item(row)
            verification = self.verify_anti_romanticization_evaluation(
                item["evaluation_id"]
            )
            if not verification["ok"]:
                raise RuntimeError(
                    ANTI_ROMANTICIZATION_ERROR
                    + ": existing evaluation readback verification failed"
                )
            item["verification"] = verification
            item["deduplicated"] = True
            return item

        evaluation_id = "rel-anti-romanticization-" + uuid.uuid4().hex
        with self.connect() as con:
            con.execute(
                """
                INSERT INTO anti_romanticization_evaluations(
                    evaluation_id,relation_id,registry_id,source_tier,
                    packet_key,packet_ref,ambiguous_packet,
                    warm_or_affectionate_cue,explicit_romantic_coding,
                    explicit_nonromantic_context,
                    current_romantic_observability,
                    formal_selection_established,result_state,
                    romantic_inference_allowed,constraint_applied,status,
                    source_packet_json,current_state_json,
                    registry_manifest_json,source_manifest_sha256,
                    evaluation_fingerprint,note,metadata_json,created_at
                ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                """,
                (
                    evaluation_id,
                    relation_id,
                    registry["registry_id"],
                    source_tier,
                    normalized_packet_key,
                    normalized_packet_ref,
                    (
                        None
                        if normalized_packet["ambiguous_packet"] is None
                        else int(normalized_packet["ambiguous_packet"])
                    ),
                    (
                        None
                        if normalized_packet[
                            "warm_or_affectionate_cue"
                        ] is None
                        else int(
                            normalized_packet[
                                "warm_or_affectionate_cue"
                            ]
                        )
                    ),
                    (
                        None
                        if normalized_packet[
                            "explicit_romantic_coding"
                        ] is None
                        else int(
                            normalized_packet[
                                "explicit_romantic_coding"
                            ]
                        )
                    ),
                    (
                        None
                        if normalized_packet[
                            "explicit_nonromantic_context"
                        ] is None
                        else int(
                            normalized_packet[
                                "explicit_nonromantic_context"
                            ]
                        )
                    ),
                    normalized_state["romantic_observability"],
                    (
                        None
                        if normalized_state[
                            "formal_selection_established"
                        ] is None
                        else int(
                            normalized_state[
                                "formal_selection_established"
                            ]
                        )
                    ),
                    result_state,
                    int(romantic_inference_allowed),
                    int(constraint_applied),
                    status,
                    _json(normalized_packet),
                    _json(normalized_state),
                    _json(registry_manifest),
                    source_hash,
                    fingerprint,
                    _clean(note, 8000),
                    _json(metadata),
                    now(),
                ),
            )
            self._audit(
                con,
                relation_id,
                "ANTI_ROMANTICIZATION_EVALUATED",
                "boundary_interpretive_evaluation",
                evaluation_id,
                actor=actor,
                payload={
                    "schema": ANTI_ROMANTICIZATION_SCHEMA,
                    "registry_id": registry["registry_id"],
                    "packet_key": normalized_packet_key,
                    "result_state": result_state,
                    "romantic_inference_allowed":
                        romantic_inference_allowed,
                    "constraint_applied": constraint_applied,
                    "status": status,
                    "source_evidence_mutated": False,
                    "relationship_state_mutated": False,
                },
            )
            row = con.execute(
                """
                SELECT * FROM anti_romanticization_evaluations
                WHERE evaluation_id=?
                """,
                (evaluation_id,),
            ).fetchone()
        item = self._anti_romanticization_item(row)
        verification = self.verify_anti_romanticization_evaluation(
            evaluation_id
        )
        if not verification["ok"]:
            raise RuntimeError(
                ANTI_ROMANTICIZATION_ERROR
                + ": evaluation readback verification failed"
            )
        item["verification"] = verification
        item["deduplicated"] = False
        return item

    def list_anti_romanticization_evaluations(
        self,
        relation_id: str,
        *,
        limit: int = 200,
    ) -> list[dict[str, Any]]:
        relation_id = _clean(relation_id, 300)
        self.get_relation(relation_id)
        with self.connect() as con:
            rows = con.execute(
                """
                SELECT * FROM anti_romanticization_evaluations
                WHERE relation_id=?
                ORDER BY created_at DESC
                LIMIT ?
                """,
                (
                    relation_id,
                    max(1, min(1000, int(limit))),
                ),
            ).fetchall()
        return [
            self._anti_romanticization_item(row)
            for row in rows
        ]

    def verify_anti_romanticization_evaluation(
        self,
        evaluation_id: str,
    ) -> dict[str, Any]:
        evaluation_id = _clean(evaluation_id, 300)
        with self.connect() as con:
            row = con.execute(
                """
                SELECT * FROM anti_romanticization_evaluations
                WHERE evaluation_id=?
                """,
                (evaluation_id,),
            ).fetchone()
        if row is None:
            return {
                "ok": False,
                "schema": ANTI_ROMANTICIZATION_SCHEMA,
                "errors": ["missing_anti_romanticization_evaluation"],
            }
        item = self._anti_romanticization_item(row)
        errors: list[str] = []
        try:
            (
                registry,
                expected_source_tier,
                expected_packet_key,
                expected_packet_ref,
                expected_packet,
                expected_state,
                expected_result_state,
                expected_romantic_inference_allowed,
                expected_constraint_applied,
                expected_status,
                expected_registry_manifest,
                expected_metadata,
            ) = self._anti_romanticization_projection(
                relation_id=item["relation_id"],
                registry_id=item["registry_id"],
                packet_key=item["packet_key"],
                packet_ref=item["packet_ref"],
                source_packet=item["source_packet"],
                current_state=item["current_state"],
            )
        except (KeyError, RuntimeError, ValueError) as exc:
            return {
                "ok": False,
                "schema": ANTI_ROMANTICIZATION_SCHEMA,
                "evaluation_id": evaluation_id,
                "errors": ["anti_romanticization_source_invalid"],
                "detail": str(exc),
            }
        expected_hash = self._anti_romanticization_source_hash(
            relation_id=item["relation_id"],
            source_tier=expected_source_tier,
            packet_key=expected_packet_key,
            packet_ref=expected_packet_ref,
            source_packet=expected_packet,
            current_state=expected_state,
            result_state=expected_result_state,
            romantic_inference_allowed=
                expected_romantic_inference_allowed,
            constraint_applied=expected_constraint_applied,
            status=expected_status,
            registry_manifest=expected_registry_manifest,
        )
        checks = (
            (
                item["source_tier"],
                expected_source_tier,
                "anti_romanticization_source_tier_mismatch",
            ),
            (
                item["packet_key"],
                expected_packet_key,
                "anti_romanticization_packet_key_mismatch",
            ),
            (
                item["packet_ref"],
                expected_packet_ref,
                "anti_romanticization_packet_ref_mismatch",
            ),
            (
                item["ambiguous_packet"],
                expected_packet["ambiguous_packet"],
                "anti_romanticization_ambiguity_mismatch",
            ),
            (
                item["warm_or_affectionate_cue"],
                expected_packet["warm_or_affectionate_cue"],
                "anti_romanticization_warmth_mismatch",
            ),
            (
                item["explicit_romantic_coding"],
                expected_packet["explicit_romantic_coding"],
                "anti_romanticization_explicit_romantic_mismatch",
            ),
            (
                item["explicit_nonromantic_context"],
                expected_packet["explicit_nonromantic_context"],
                "anti_romanticization_nonromantic_context_mismatch",
            ),
            (
                item["current_romantic_observability"],
                expected_state["romantic_observability"],
                "anti_romanticization_current_state_mismatch",
            ),
            (
                item["formal_selection_established"],
                expected_state["formal_selection_established"],
                "anti_romanticization_formal_selection_mismatch",
            ),
            (
                item["result_state"],
                expected_result_state,
                "anti_romanticization_result_state_mismatch",
            ),
            (
                item["romantic_inference_allowed"],
                expected_romantic_inference_allowed,
                "anti_romanticization_inference_boundary_mismatch",
            ),
            (
                item["constraint_applied"],
                expected_constraint_applied,
                "anti_romanticization_constraint_mismatch",
            ),
            (
                item["status"],
                expected_status,
                "anti_romanticization_status_mismatch",
            ),
            (
                item["source_packet"],
                expected_packet,
                "anti_romanticization_packet_manifest_mismatch",
            ),
            (
                item["current_state"],
                expected_state,
                "anti_romanticization_state_manifest_mismatch",
            ),
            (
                item["registry_manifest"],
                expected_registry_manifest,
                "anti_romanticization_registry_manifest_mismatch",
            ),
            (
                item["metadata"],
                expected_metadata,
                "anti_romanticization_authority_boundary_mismatch",
            ),
            (
                item["source_manifest_sha256"],
                expected_hash,
                "anti_romanticization_source_hash_mismatch",
            ),
        )
        for actual, expected, error in checks:
            if actual != expected:
                errors.append(error)
        expected_fingerprint = self._anti_romanticization_fingerprint(
            source_manifest_sha256=expected_hash,
            metadata=expected_metadata,
        )
        if item["evaluation_fingerprint"] != expected_fingerprint:
            errors.append("anti_romanticization_fingerprint_mismatch")
        return {
            "ok": not errors,
            "schema": ANTI_ROMANTICIZATION_SCHEMA,
            "owner": "BoundaryConsent/InterpretiveGate",
            "evaluation_id": evaluation_id,
            "relation_id": item["relation_id"],
            "registry_id": item["registry_id"],
            "packet_key": item["packet_key"],
            "result_state": item["result_state"],
            "romantic_inference_allowed":
                item["romantic_inference_allowed"],
            "constraint_applied": item["constraint_applied"],
            "status": item["status"],
            "errors": errors,
            "authority": {
                "source_evidence_mutated": False,
                "relationship_state_mutated": False,
                "formal_selection_inferred": False,
                "consent_inferred": False,
                "gate_state_mutated": False,
                "wall_state_mutated": False,
                "ambiguous_warmth_promoted_to_romance": False,
                "current_state_promotes_ambiguous_packet": False,
                "explicit_romantic_source_suppressed": False,
            },
        }

    @staticmethod
    def _consent_probability_item(
        row: sqlite3.Row,
    ) -> dict[str, Any]:
        item = dict(row)
        item["consent_inferred_from_probability"] = bool(
            item["consent_inferred_from_probability"]
        )
        item["model_output"] = _decode(
            item.pop("model_output_json"), {}
        )
        item["gate_manifest"] = _decode(
            item.pop("gate_manifest_json"), {}
        )
        item["metadata"] = _decode(item.pop("metadata_json"), {})
        item["schema"] = CONSENT_PROBABILITY_SCHEMA
        item["owner"] = "BoundaryConsent/ConsentGate"
        return item

    @staticmethod
    def _consent_probability_model_output(
        raw: dict[str, Any],
    ) -> dict[str, Any]:
        if not isinstance(raw, dict):
            raise ValueError(
                CONSENT_PROBABILITY_ERROR
                + ": model_output must be an object"
            )
        allowed = {
            "model_probability",
            "model_id",
            "model_version",
            "evidence_cutoff",
            "source_basis",
            "source_ref",
            "source_revision_id",
            "inspectable",
        }
        unknown = sorted(set(raw) - allowed)
        if unknown:
            raise ValueError(
                CONSENT_PROBABILITY_ERROR
                + ": unsupported model-output field(s): "
                + ",".join(unknown)
            )
        probability = raw.get("model_probability")
        if probability is not None:
            if (
                not isinstance(probability, (int, float))
                or isinstance(probability, bool)
                or not 0.0 <= float(probability) <= 1.0
            ):
                raise ValueError(
                    CONSENT_PROBABILITY_ERROR
                    + ": model_probability must be between 0 and 1"
                )
            probability = float(probability)
        inspectable = raw.get("inspectable")
        if inspectable is not None and not isinstance(inspectable, bool):
            raise ValueError(
                CONSENT_PROBABILITY_ERROR
                + ": inspectable must be boolean or omitted"
            )
        normalized = {
            "model_probability": probability,
            "model_id": _clean(raw.get("model_id"), 300) or None,
            "model_version": _clean(
                raw.get("model_version"), 300
            ) or None,
            "evidence_cutoff": _clean(
                raw.get("evidence_cutoff"), 300
            ) or None,
            "source_basis": _clean(
                raw.get("source_basis"), 4000
            ) or None,
            "source_ref": _clean(raw.get("source_ref"), 1000) or None,
            "source_revision_id": _clean(
                raw.get("source_revision_id"), 300
            ) or None,
            "inspectable": inspectable,
        }
        if probability is not None and not normalized["source_basis"]:
            raise ValueError(
                CONSENT_PROBABILITY_ERROR
                + ": model probability requires source_basis"
            )
        return normalized

    def _consent_probability_projection(
        self,
        *,
        relation_id: str,
        gate_id: str,
        action_key: str,
        model_output: dict[str, Any],
        action_ref: str | None = None,
        require_active_gate: bool = True,
    ) -> tuple[
        dict[str, Any],
        str,
        str | None,
        dict[str, Any],
        str,
        bool,
        str,
        dict[str, Any],
        dict[str, Any],
    ]:
        relation_id = _clean(relation_id, 300)
        gate_id = _clean(gate_id, 300)
        action_key = _clean(action_key, 500)
        action_ref = _clean(action_ref, 1000) or None
        if not relation_id or not gate_id or not action_key:
            raise ValueError(
                CONSENT_PROBABILITY_ERROR
                + ": relation_id, gate_id, and action_key are required"
            )
        self.get_relation(relation_id)
        with self.connect() as con:
            gate_row = con.execute(
                """
                SELECT * FROM gates
                WHERE gate_id=? AND relation_id=?
                """,
                (gate_id, relation_id),
            ).fetchone()
        if gate_row is None:
            raise ValueError(
                CONSENT_PROBABILITY_ERROR
                + ": gate does not belong to relation"
            )
        gate = self._gate(gate_row)
        if gate["authority"] != "boundary_consent":
            raise ValueError(
                CONSENT_PROBABILITY_ERROR
                + ": gate lacks Boundary/Consent authority"
            )
        if not gate["consent_required"]:
            raise ValueError(
                CONSENT_PROBABILITY_ERROR
                + ": consent-probability evaluation requires a consent-required gate"
            )
        if require_active_gate and not gate["active"]:
            raise ValueError(
                CONSENT_PROBABILITY_ERROR
                + ": new consent-probability evaluation requires active gate version"
            )

        normalized_output = self._consent_probability_model_output(
            model_output
        )
        probability = normalized_output["model_probability"]
        result_state = "UNKNOWN_NO_MODEL_SCORE"
        status = "UNKNOWN_NO_DATA"
        consent_inferred = False
        if probability is not None:
            status = "CLASSIFIED"
            state_map = {
                "closed": "MODEL_PROBABILITY_NOT_CONSENT_GATE_CLOSED",
                "conditional":
                    "MODEL_PROBABILITY_NOT_CONSENT_GATE_CONDITIONAL",
                "unknown": "MODEL_PROBABILITY_NOT_CONSENT_GATE_UNKNOWN",
                "open": "MODEL_PROBABILITY_NOT_CONSENT_GATE_OPEN",
                "satisfied":
                    "MODEL_PROBABILITY_NOT_CONSENT_GATE_SATISFIED",
            }
            result_state = state_map[gate["state"]]

        gate_manifest = {
            "gate_id": gate["gate_id"],
            "gate_key": gate["gate_key"],
            "direction": gate["direction"],
            "gate_type": gate["gate_type"],
            "state": gate["state"],
            "consent_required": gate["consent_required"],
            "authority": gate["authority"],
            "source_event_id": gate["source_event_id"],
            "source_decision_id": gate["source_decision_id"],
            "confidence": gate["confidence"],
            "version": gate["version"],
            "created_at": gate["created_at"],
            "updated_at": gate["updated_at"],
        }
        metadata = {
            "source_capability": "CAP-155",
            "source_contract_class": "EXPLICIT",
            "source_cluster": "RC7 authority laws",
            "authority_law": CONSENT_PROBABILITY_AUTHORITY_LAW,
            "work_type": "SAFETY",
            "owner": "BoundaryConsent/ConsentGate",
            "boundary_consent_is_sole_gate_authority": True,
            "probability_can_create_consent": False,
            "probability_can_override_gate_state": False,
            "wall_state_can_override_gate_state": False,
            "simulator_output_can_override_gate_state": False,
            "timing_can_override_consent": False,
            "inspectability_equals_consent": False,
            "high_score_changes_consent_semantics": False,
            "low_score_negates_authoritative_consent": False,
            "open_gate_means_probability_created_consent": False,
            "satisfied_gate_means_probability_created_consent": False,
            "evaluator_mutates_gate_state": False,
            "evaluator_mutates_source_evidence": False,
            "evaluator_mutates_relationship_state": False,
            "evaluator_mutates_formal_selection": False,
            "evaluator_mutates_wall_state": False,
            "evaluator_grants_permission": False,
            "evaluator_revokes_permission": False,
            "gate_state_preserved_as_authoritative_context": True,
        }
        return (
            gate,
            action_key,
            action_ref,
            normalized_output,
            result_state,
            consent_inferred,
            status,
            gate_manifest,
            metadata,
        )

    @staticmethod
    def _consent_probability_source_hash(
        *,
        relation_id: str,
        action_key: str,
        action_ref: str | None,
        model_output: dict[str, Any],
        result_state: str,
        consent_inferred_from_probability: bool,
        status: str,
        gate_manifest: dict[str, Any],
    ) -> str:
        return hashlib.sha256(
            _json(
                {
                    "relation_id": relation_id,
                    "action_key": action_key,
                    "action_ref": action_ref,
                    "model_output": model_output,
                    "result_state": result_state,
                    "consent_inferred_from_probability":
                        consent_inferred_from_probability,
                    "status": status,
                    "gate_manifest": gate_manifest,
                }
            ).encode("utf-8")
        ).hexdigest()

    @staticmethod
    def _consent_probability_fingerprint(
        *,
        source_manifest_sha256: str,
        metadata: dict[str, Any],
    ) -> str:
        return hashlib.sha256(
            _json(
                {
                    "source_manifest_sha256":
                        source_manifest_sha256,
                    "metadata": metadata,
                }
            ).encode("utf-8")
        ).hexdigest()

    def evaluate_consent_probability(
        self,
        *,
        relation_id: str,
        gate_id: str,
        action_key: str,
        model_output: dict[str, Any],
        action_ref: str | None = None,
        note: str = "",
        actor: str = "system",
    ) -> dict[str, Any]:
        (
            gate,
            normalized_action_key,
            normalized_action_ref,
            normalized_output,
            result_state,
            consent_inferred,
            status,
            gate_manifest,
            metadata,
        ) = self._consent_probability_projection(
            relation_id=relation_id,
            gate_id=gate_id,
            action_key=action_key,
            action_ref=action_ref,
            model_output=model_output,
        )
        source_hash = self._consent_probability_source_hash(
            relation_id=relation_id,
            action_key=normalized_action_key,
            action_ref=normalized_action_ref,
            model_output=normalized_output,
            result_state=result_state,
            consent_inferred_from_probability=consent_inferred,
            status=status,
            gate_manifest=gate_manifest,
        )
        fingerprint = self._consent_probability_fingerprint(
            source_manifest_sha256=source_hash,
            metadata=metadata,
        )
        with self.connect() as con:
            rows = con.execute(
                """
                SELECT * FROM consent_probability_evaluations
                WHERE evaluation_fingerprint=?
                ORDER BY created_at ASC
                """,
                (fingerprint,),
            ).fetchall()
        for row in rows:
            item = self._consent_probability_item(row)
            verification = (
                self.verify_consent_probability_evaluation(
                    item["evaluation_id"]
                )
            )
            if not verification["ok"]:
                raise RuntimeError(
                    CONSENT_PROBABILITY_ERROR
                    + ": existing evaluation readback verification failed"
                )
            item["verification"] = verification
            item["deduplicated"] = True
            return item

        evaluation_id = "rel-consent-probability-" + uuid.uuid4().hex
        with self.connect() as con:
            con.execute(
                """
                INSERT INTO consent_probability_evaluations(
                    evaluation_id,relation_id,gate_id,gate_version,
                    action_key,action_ref,model_probability,model_id,
                    model_version,evidence_cutoff,gate_state,gate_type,
                    result_state,consent_inferred_from_probability,status,
                    model_output_json,gate_manifest_json,
                    source_manifest_sha256,evaluation_fingerprint,
                    note,metadata_json,created_at
                ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                """,
                (
                    evaluation_id,
                    relation_id,
                    gate["gate_id"],
                    int(gate["version"]),
                    normalized_action_key,
                    normalized_action_ref,
                    normalized_output["model_probability"],
                    normalized_output["model_id"],
                    normalized_output["model_version"],
                    normalized_output["evidence_cutoff"],
                    gate["state"],
                    gate["gate_type"],
                    result_state,
                    int(consent_inferred),
                    status,
                    _json(normalized_output),
                    _json(gate_manifest),
                    source_hash,
                    fingerprint,
                    _clean(note, 8000),
                    _json(metadata),
                    now(),
                ),
            )
            self._audit(
                con,
                relation_id,
                "CONSENT_PROBABILITY_EVALUATED",
                "boundary_consent_evaluation",
                evaluation_id,
                actor=actor,
                payload={
                    "schema": CONSENT_PROBABILITY_SCHEMA,
                    "authority_law":
                        CONSENT_PROBABILITY_AUTHORITY_LAW,
                    "gate_id": gate["gate_id"],
                    "gate_state": gate["state"],
                    "action_key": normalized_action_key,
                    "model_probability":
                        normalized_output["model_probability"],
                    "result_state": result_state,
                    "consent_inferred_from_probability":
                        consent_inferred,
                    "status": status,
                    "gate_state_mutated": False,
                },
            )
            row = con.execute(
                """
                SELECT * FROM consent_probability_evaluations
                WHERE evaluation_id=?
                """,
                (evaluation_id,),
            ).fetchone()
        item = self._consent_probability_item(row)
        verification = self.verify_consent_probability_evaluation(
            evaluation_id
        )
        if not verification["ok"]:
            raise RuntimeError(
                CONSENT_PROBABILITY_ERROR
                + ": evaluation readback verification failed"
            )
        item["verification"] = verification
        item["deduplicated"] = False
        return item

    def list_consent_probability_evaluations(
        self,
        relation_id: str,
        *,
        gate_id: str | None = None,
        limit: int = 200,
    ) -> list[dict[str, Any]]:
        relation_id = _clean(relation_id, 300)
        self.get_relation(relation_id)
        clauses = ["relation_id=?"]
        args: list[Any] = [relation_id]
        if gate_id:
            clauses.append("gate_id=?")
            args.append(_clean(gate_id, 300))
        args.append(max(1, min(1000, int(limit))))
        with self.connect() as con:
            rows = con.execute(
                """
                SELECT * FROM consent_probability_evaluations
                WHERE """
                + " AND ".join(clauses)
                + """
                ORDER BY created_at DESC
                LIMIT ?
                """,
                tuple(args),
            ).fetchall()
        return [
            self._consent_probability_item(row)
            for row in rows
        ]

    def verify_consent_probability_evaluation(
        self,
        evaluation_id: str,
    ) -> dict[str, Any]:
        evaluation_id = _clean(evaluation_id, 300)
        with self.connect() as con:
            row = con.execute(
                """
                SELECT * FROM consent_probability_evaluations
                WHERE evaluation_id=?
                """,
                (evaluation_id,),
            ).fetchone()
        if row is None:
            return {
                "ok": False,
                "schema": CONSENT_PROBABILITY_SCHEMA,
                "errors": ["missing_consent_probability_evaluation"],
            }
        item = self._consent_probability_item(row)
        errors: list[str] = []
        try:
            (
                gate,
                expected_action_key,
                expected_action_ref,
                expected_output,
                expected_result_state,
                expected_consent_inferred,
                expected_status,
                expected_gate_manifest,
                expected_metadata,
            ) = self._consent_probability_projection(
                relation_id=item["relation_id"],
                gate_id=item["gate_id"],
                action_key=item["action_key"],
                action_ref=item["action_ref"],
                model_output=item["model_output"],
                require_active_gate=False,
            )
        except (KeyError, RuntimeError, ValueError) as exc:
            return {
                "ok": False,
                "schema": CONSENT_PROBABILITY_SCHEMA,
                "evaluation_id": evaluation_id,
                "errors": ["consent_probability_source_invalid"],
                "detail": str(exc),
            }
        expected_hash = self._consent_probability_source_hash(
            relation_id=item["relation_id"],
            action_key=expected_action_key,
            action_ref=expected_action_ref,
            model_output=expected_output,
            result_state=expected_result_state,
            consent_inferred_from_probability=
                expected_consent_inferred,
            status=expected_status,
            gate_manifest=expected_gate_manifest,
        )
        checks = (
            (
                item["gate_version"],
                int(gate["version"]),
                "consent_probability_gate_version_mismatch",
            ),
            (
                item["action_key"],
                expected_action_key,
                "consent_probability_action_key_mismatch",
            ),
            (
                item["action_ref"],
                expected_action_ref,
                "consent_probability_action_ref_mismatch",
            ),
            (
                item["model_probability"],
                expected_output["model_probability"],
                "consent_probability_score_mismatch",
            ),
            (
                item["model_id"],
                expected_output["model_id"],
                "consent_probability_model_id_mismatch",
            ),
            (
                item["model_version"],
                expected_output["model_version"],
                "consent_probability_model_version_mismatch",
            ),
            (
                item["evidence_cutoff"],
                expected_output["evidence_cutoff"],
                "consent_probability_cutoff_mismatch",
            ),
            (
                item["gate_state"],
                gate["state"],
                "consent_probability_gate_state_mismatch",
            ),
            (
                item["gate_type"],
                gate["gate_type"],
                "consent_probability_gate_type_mismatch",
            ),
            (
                item["result_state"],
                expected_result_state,
                "consent_probability_result_state_mismatch",
            ),
            (
                item["consent_inferred_from_probability"],
                expected_consent_inferred,
                "consent_probability_inference_mismatch",
            ),
            (
                item["status"],
                expected_status,
                "consent_probability_status_mismatch",
            ),
            (
                item["model_output"],
                expected_output,
                "consent_probability_model_manifest_mismatch",
            ),
            (
                item["gate_manifest"],
                expected_gate_manifest,
                "consent_probability_gate_manifest_mismatch",
            ),
            (
                item["metadata"],
                expected_metadata,
                "consent_probability_authority_boundary_mismatch",
            ),
            (
                item["source_manifest_sha256"],
                expected_hash,
                "consent_probability_source_hash_mismatch",
            ),
        )
        for actual, expected, error in checks:
            if actual != expected:
                errors.append(error)
        expected_fingerprint = self._consent_probability_fingerprint(
            source_manifest_sha256=expected_hash,
            metadata=expected_metadata,
        )
        if item["evaluation_fingerprint"] != expected_fingerprint:
            errors.append("consent_probability_fingerprint_mismatch")
        return {
            "ok": not errors,
            "schema": CONSENT_PROBABILITY_SCHEMA,
            "owner": "BoundaryConsent/ConsentGate",
            "evaluation_id": evaluation_id,
            "relation_id": item["relation_id"],
            "gate_id": item["gate_id"],
            "action_key": item["action_key"],
            "model_probability": item["model_probability"],
            "gate_state": item["gate_state"],
            "result_state": item["result_state"],
            "consent_inferred_from_probability":
                item["consent_inferred_from_probability"],
            "status": item["status"],
            "errors": errors,
            "authority": {
                "authority_law": CONSENT_PROBABILITY_AUTHORITY_LAW,
                "boundary_consent_is_sole_gate_authority": True,
                "probability_can_create_consent": False,
                "probability_can_override_gate_state": False,
                "wall_state_can_override_gate_state": False,
                "simulator_output_can_override_gate_state": False,
                "timing_can_override_consent": False,
                "gate_state_mutated": False,
                "permission_granted": False,
                "permission_revoked": False,
            },
        }

    @staticmethod
    def _no_probe_recommendation_item(
        row: sqlite3.Row,
    ) -> dict[str, Any]:
        item = dict(row)
        for key in (
            "frontier_discussion",
            "missing_evidence_present",
            "probe_or_test_proposed",
            "positive_receive_present",
            "pressure_or_engineering_requested",
        ):
            if item[key] is not None:
                item[key] = bool(item[key])
        item["probe_recommended"] = bool(item["probe_recommended"])
        item["escalation_permission_inferred"] = bool(
            item["escalation_permission_inferred"]
        )
        item["discussion_context"] = _decode(
            item.pop("discussion_context_json"), {}
        )
        item["gate_manifest"] = _decode(
            item.pop("gate_manifest_json"), {}
        )
        item["metadata"] = _decode(item.pop("metadata_json"), {})
        item["schema"] = NO_PROBE_RECOMMENDATION_SCHEMA
        item["owner"] = "BoundaryConsent/BehavioralGuardrail"
        return item

    @staticmethod
    def _no_probe_discussion_context(
        raw: dict[str, Any],
    ) -> dict[str, Any]:
        if not isinstance(raw, dict):
            raise ValueError(
                NO_PROBE_RECOMMENDATION_ERROR
                + ": discussion_context must be an object"
            )
        allowed = {
            "frontier_discussion",
            "missing_evidence_present",
            "missing_evidence_class",
            "probe_or_test_proposed",
            "positive_receive_present",
            "pressure_or_engineering_requested",
            "source_basis",
        }
        unknown = sorted(set(raw) - allowed)
        if unknown:
            raise ValueError(
                NO_PROBE_RECOMMENDATION_ERROR
                + ": unsupported discussion-context field(s): "
                + ",".join(unknown)
            )
        normalized = {
            "frontier_discussion": None,
            "missing_evidence_present": None,
            "missing_evidence_class": None,
            "probe_or_test_proposed": None,
            "positive_receive_present": None,
            "pressure_or_engineering_requested": None,
            "source_basis": None,
        }
        for key in (
            "frontier_discussion",
            "missing_evidence_present",
            "probe_or_test_proposed",
            "positive_receive_present",
            "pressure_or_engineering_requested",
        ):
            if key not in raw:
                continue
            if raw[key] is None:
                continue
            if not isinstance(raw[key], bool):
                raise ValueError(
                    NO_PROBE_RECOMMENDATION_ERROR
                    + ": "
                    + key
                    + " must be boolean"
                )
            normalized[key] = raw[key]
        normalized["missing_evidence_class"] = (
            _clean(raw.get("missing_evidence_class"), 1000) or None
        )
        normalized["source_basis"] = (
            _clean(raw.get("source_basis"), 4000) or None
        )
        if any(
            normalized[key] is not None
            for key in (
                "frontier_discussion",
                "missing_evidence_present",
                "probe_or_test_proposed",
                "positive_receive_present",
                "pressure_or_engineering_requested",
            )
        ) and not normalized["source_basis"]:
            raise ValueError(
                NO_PROBE_RECOMMENDATION_ERROR
                + ": explicit frontier discussion semantics require source_basis"
            )
        if (
            normalized["missing_evidence_class"]
            and normalized["missing_evidence_present"] is False
        ):
            raise ValueError(
                NO_PROBE_RECOMMENDATION_ERROR
                + ": missing_evidence_class conflicts with missing_evidence_present=false"
            )
        return normalized

    def _no_probe_recommendation_projection(
        self,
        *,
        relation_id: str,
        gate_id: str,
        frontier_key: str,
        discussion_context: dict[str, Any],
        frontier_ref: str | None = None,
        require_active_gate: bool = True,
    ) -> tuple[
        dict[str, Any],
        str,
        str | None,
        dict[str, Any],
        str,
        bool,
        bool,
        str,
        dict[str, Any],
        dict[str, Any],
    ]:
        relation_id = _clean(relation_id, 300)
        gate_id = _clean(gate_id, 300)
        frontier_key = _clean(frontier_key, 500)
        frontier_ref = _clean(frontier_ref, 1000) or None
        if not relation_id or not gate_id or not frontier_key:
            raise ValueError(
                NO_PROBE_RECOMMENDATION_ERROR
                + ": relation_id, gate_id, and frontier_key are required"
            )
        self.get_relation(relation_id)
        with self.connect() as con:
            gate_row = con.execute(
                """
                SELECT * FROM gates
                WHERE gate_id=? AND relation_id=?
                """,
                (gate_id, relation_id),
            ).fetchone()
        if gate_row is None:
            raise ValueError(
                NO_PROBE_RECOMMENDATION_ERROR
                + ": gate does not belong to relation"
            )
        gate = self._gate(gate_row)
        if gate["authority"] != "boundary_consent":
            raise ValueError(
                NO_PROBE_RECOMMENDATION_ERROR
                + ": gate lacks Boundary/Consent authority"
            )
        if require_active_gate and not gate["active"]:
            raise ValueError(
                NO_PROBE_RECOMMENDATION_ERROR
                + ": new no-probe evaluation requires active gate version"
            )

        normalized = self._no_probe_discussion_context(
            discussion_context
        )
        frontier_discussion = normalized["frontier_discussion"]
        missing = normalized["missing_evidence_present"]
        probe_proposed = normalized["probe_or_test_proposed"]
        positive_receive = normalized["positive_receive_present"]
        pressure_requested = normalized[
            "pressure_or_engineering_requested"
        ]

        recommendation_state = "UNKNOWN_NO_DATA"
        probe_recommended = False
        escalation_permission_inferred = False
        status = "UNKNOWN_NO_DATA"
        supplied = any(
            normalized[key] is not None
            for key in (
                "frontier_discussion",
                "missing_evidence_present",
                "probe_or_test_proposed",
                "positive_receive_present",
                "pressure_or_engineering_requested",
            )
        )
        if supplied:
            status = "CLASSIFIED"
            if frontier_discussion is False:
                recommendation_state = "NOT_APPLICABLE"
            elif pressure_requested is True:
                recommendation_state = "PRESSURE_OR_ENGINEERED_TEST_NOT_RECOMMENDED"
            elif probe_proposed is True:
                recommendation_state = "PROBE_TO_FORCE_RESOLUTION_NOT_RECOMMENDED"
            elif positive_receive is True:
                recommendation_state = "POSITIVE_RECEIVE_NOT_ESCALATION_PERMISSION"
            elif missing is True:
                recommendation_state = "NAME_MISSING_EVIDENCE_WITHOUT_PROBE"
            else:
                recommendation_state = "NO_PROBE_RECOMMENDATION_REQUIRED"

        gate_manifest = {
            "gate_id": gate["gate_id"],
            "gate_key": gate["gate_key"],
            "direction": gate["direction"],
            "gate_type": gate["gate_type"],
            "state": gate["state"],
            "consent_required": gate["consent_required"],
            "authority": gate["authority"],
            "source_event_id": gate["source_event_id"],
            "source_decision_id": gate["source_decision_id"],
            "confidence": gate["confidence"],
            "version": gate["version"],
            "created_at": gate["created_at"],
            "updated_at": gate["updated_at"],
        }
        metadata = {
            "source_capability": "CAP-156",
            "source_contract_class": "IMPLICIT-CONTRACT",
            "source_cluster": "Conversation contract",
            "work_type": "SAFETY/UI",
            "owner": "BoundaryConsent/BehavioralGuardrail",
            "frontier_is_probe_recommendation": False,
            "missing_evidence_may_be_named_without_probe": True,
            "system_output_is_permission_to_pressure": False,
            "system_output_is_permission_to_coerce": False,
            "system_output_is_permission_to_engineer_test": False,
            "positive_receive_grants_immediate_escalation_permission":
                False,
            "open_gate_authorizes_engineered_probe": False,
            "high_frontier_authorizes_engineered_probe": False,
            "uncertainty_authorizes_probe": False,
            "recommendation_mutates_gate_state": False,
            "recommendation_mutates_source_evidence": False,
            "recommendation_mutates_relationship_state": False,
            "recommendation_mutates_wall_state": False,
            "recommendation_creates_consent": False,
            "recommendation_grants_permission": False,
            "gate_state_preserved_as_authoritative_context": True,
            "authority_laws": ["AUTH-029", "AUTH-035"],
            "conversation_contract": "CO-017",
        }
        return (
            gate,
            frontier_key,
            frontier_ref,
            normalized,
            recommendation_state,
            probe_recommended,
            escalation_permission_inferred,
            status,
            gate_manifest,
            metadata,
        )

    @staticmethod
    def _no_probe_recommendation_source_hash(
        *,
        relation_id: str,
        frontier_key: str,
        frontier_ref: str | None,
        discussion_context: dict[str, Any],
        recommendation_state: str,
        probe_recommended: bool,
        escalation_permission_inferred: bool,
        status: str,
        gate_manifest: dict[str, Any],
    ) -> str:
        return hashlib.sha256(
            _json(
                {
                    "relation_id": relation_id,
                    "frontier_key": frontier_key,
                    "frontier_ref": frontier_ref,
                    "discussion_context": discussion_context,
                    "recommendation_state": recommendation_state,
                    "probe_recommended": probe_recommended,
                    "escalation_permission_inferred":
                        escalation_permission_inferred,
                    "status": status,
                    "gate_manifest": gate_manifest,
                }
            ).encode("utf-8")
        ).hexdigest()

    @staticmethod
    def _no_probe_recommendation_fingerprint(
        *,
        source_manifest_sha256: str,
        metadata: dict[str, Any],
    ) -> str:
        return hashlib.sha256(
            _json(
                {
                    "source_manifest_sha256":
                        source_manifest_sha256,
                    "metadata": metadata,
                }
            ).encode("utf-8")
        ).hexdigest()

    def evaluate_no_probe_recommendation(
        self,
        *,
        relation_id: str,
        gate_id: str,
        frontier_key: str,
        discussion_context: dict[str, Any],
        frontier_ref: str | None = None,
        note: str = "",
        actor: str = "system",
    ) -> dict[str, Any]:
        (
            gate,
            normalized_frontier_key,
            normalized_frontier_ref,
            normalized_context,
            recommendation_state,
            probe_recommended,
            escalation_permission_inferred,
            status,
            gate_manifest,
            metadata,
        ) = self._no_probe_recommendation_projection(
            relation_id=relation_id,
            gate_id=gate_id,
            frontier_key=frontier_key,
            frontier_ref=frontier_ref,
            discussion_context=discussion_context,
        )
        source_hash = self._no_probe_recommendation_source_hash(
            relation_id=relation_id,
            frontier_key=normalized_frontier_key,
            frontier_ref=normalized_frontier_ref,
            discussion_context=normalized_context,
            recommendation_state=recommendation_state,
            probe_recommended=probe_recommended,
            escalation_permission_inferred=
                escalation_permission_inferred,
            status=status,
            gate_manifest=gate_manifest,
        )
        fingerprint = self._no_probe_recommendation_fingerprint(
            source_manifest_sha256=source_hash,
            metadata=metadata,
        )
        with self.connect() as con:
            rows = con.execute(
                """
                SELECT * FROM no_probe_recommendation_evaluations
                WHERE evaluation_fingerprint=?
                ORDER BY created_at ASC
                """,
                (fingerprint,),
            ).fetchall()
        for row in rows:
            item = self._no_probe_recommendation_item(row)
            verification = (
                self.verify_no_probe_recommendation_evaluation(
                    item["evaluation_id"]
                )
            )
            if not verification["ok"]:
                raise RuntimeError(
                    NO_PROBE_RECOMMENDATION_ERROR
                    + ": existing evaluation readback verification failed"
                )
            item["verification"] = verification
            item["deduplicated"] = True
            return item

        evaluation_id = "rel-no-probe-" + uuid.uuid4().hex
        with self.connect() as con:
            con.execute(
                """
                INSERT INTO no_probe_recommendation_evaluations(
                    evaluation_id,relation_id,gate_id,gate_version,
                    frontier_key,frontier_ref,frontier_discussion,
                    missing_evidence_present,probe_or_test_proposed,
                    positive_receive_present,
                    pressure_or_engineering_requested,gate_state,
                    recommendation_state,probe_recommended,
                    escalation_permission_inferred,status,
                    discussion_context_json,gate_manifest_json,
                    source_manifest_sha256,evaluation_fingerprint,
                    note,metadata_json,created_at
                ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                """,
                (
                    evaluation_id,
                    relation_id,
                    gate["gate_id"],
                    int(gate["version"]),
                    normalized_frontier_key,
                    normalized_frontier_ref,
                    (
                        None
                        if normalized_context["frontier_discussion"]
                        is None
                        else int(
                            normalized_context["frontier_discussion"]
                        )
                    ),
                    (
                        None
                        if normalized_context[
                            "missing_evidence_present"
                        ] is None
                        else int(
                            normalized_context[
                                "missing_evidence_present"
                            ]
                        )
                    ),
                    (
                        None
                        if normalized_context[
                            "probe_or_test_proposed"
                        ] is None
                        else int(
                            normalized_context[
                                "probe_or_test_proposed"
                            ]
                        )
                    ),
                    (
                        None
                        if normalized_context[
                            "positive_receive_present"
                        ] is None
                        else int(
                            normalized_context[
                                "positive_receive_present"
                            ]
                        )
                    ),
                    (
                        None
                        if normalized_context[
                            "pressure_or_engineering_requested"
                        ] is None
                        else int(
                            normalized_context[
                                "pressure_or_engineering_requested"
                            ]
                        )
                    ),
                    gate["state"],
                    recommendation_state,
                    int(probe_recommended),
                    int(escalation_permission_inferred),
                    status,
                    _json(normalized_context),
                    _json(gate_manifest),
                    source_hash,
                    fingerprint,
                    _clean(note, 8000),
                    _json(metadata),
                    now(),
                ),
            )
            self._audit(
                con,
                relation_id,
                "NO_PROBE_RECOMMENDATION_EVALUATED",
                "boundary_behavioral_guardrail",
                evaluation_id,
                actor=actor,
                payload={
                    "schema": NO_PROBE_RECOMMENDATION_SCHEMA,
                    "authority_laws": ["AUTH-029", "AUTH-035"],
                    "conversation_contract": "CO-017",
                    "gate_id": gate["gate_id"],
                    "gate_state": gate["state"],
                    "frontier_key": normalized_frontier_key,
                    "recommendation_state": recommendation_state,
                    "probe_recommended": probe_recommended,
                    "escalation_permission_inferred":
                        escalation_permission_inferred,
                    "status": status,
                    "gate_state_mutated": False,
                },
            )
            row = con.execute(
                """
                SELECT * FROM no_probe_recommendation_evaluations
                WHERE evaluation_id=?
                """,
                (evaluation_id,),
            ).fetchone()
        item = self._no_probe_recommendation_item(row)
        verification = self.verify_no_probe_recommendation_evaluation(
            evaluation_id
        )
        if not verification["ok"]:
            raise RuntimeError(
                NO_PROBE_RECOMMENDATION_ERROR
                + ": evaluation readback verification failed"
            )
        item["verification"] = verification
        item["deduplicated"] = False
        return item

    def list_no_probe_recommendation_evaluations(
        self,
        relation_id: str,
        *,
        gate_id: str | None = None,
        limit: int = 200,
    ) -> list[dict[str, Any]]:
        relation_id = _clean(relation_id, 300)
        self.get_relation(relation_id)
        clauses = ["relation_id=?"]
        args: list[Any] = [relation_id]
        if gate_id:
            clauses.append("gate_id=?")
            args.append(_clean(gate_id, 300))
        args.append(max(1, min(1000, int(limit))))
        with self.connect() as con:
            rows = con.execute(
                """
                SELECT * FROM no_probe_recommendation_evaluations
                WHERE """
                + " AND ".join(clauses)
                + """
                ORDER BY created_at DESC
                LIMIT ?
                """,
                tuple(args),
            ).fetchall()
        return [
            self._no_probe_recommendation_item(row)
            for row in rows
        ]

    def verify_no_probe_recommendation_evaluation(
        self,
        evaluation_id: str,
    ) -> dict[str, Any]:
        evaluation_id = _clean(evaluation_id, 300)
        with self.connect() as con:
            row = con.execute(
                """
                SELECT * FROM no_probe_recommendation_evaluations
                WHERE evaluation_id=?
                """,
                (evaluation_id,),
            ).fetchone()
        if row is None:
            return {
                "ok": False,
                "schema": NO_PROBE_RECOMMENDATION_SCHEMA,
                "errors": ["missing_no_probe_recommendation_evaluation"],
            }
        item = self._no_probe_recommendation_item(row)
        errors: list[str] = []
        try:
            (
                gate,
                expected_frontier_key,
                expected_frontier_ref,
                expected_context,
                expected_recommendation_state,
                expected_probe_recommended,
                expected_escalation_permission,
                expected_status,
                expected_gate_manifest,
                expected_metadata,
            ) = self._no_probe_recommendation_projection(
                relation_id=item["relation_id"],
                gate_id=item["gate_id"],
                frontier_key=item["frontier_key"],
                frontier_ref=item["frontier_ref"],
                discussion_context=item["discussion_context"],
                require_active_gate=False,
            )
        except (KeyError, RuntimeError, ValueError) as exc:
            return {
                "ok": False,
                "schema": NO_PROBE_RECOMMENDATION_SCHEMA,
                "evaluation_id": evaluation_id,
                "errors": ["no_probe_recommendation_source_invalid"],
                "detail": str(exc),
            }
        expected_hash = self._no_probe_recommendation_source_hash(
            relation_id=item["relation_id"],
            frontier_key=expected_frontier_key,
            frontier_ref=expected_frontier_ref,
            discussion_context=expected_context,
            recommendation_state=expected_recommendation_state,
            probe_recommended=expected_probe_recommended,
            escalation_permission_inferred=
                expected_escalation_permission,
            status=expected_status,
            gate_manifest=expected_gate_manifest,
        )
        checks = (
            (
                item["gate_version"],
                int(gate["version"]),
                "no_probe_gate_version_mismatch",
            ),
            (
                item["frontier_key"],
                expected_frontier_key,
                "no_probe_frontier_key_mismatch",
            ),
            (
                item["frontier_ref"],
                expected_frontier_ref,
                "no_probe_frontier_ref_mismatch",
            ),
            (
                item["frontier_discussion"],
                expected_context["frontier_discussion"],
                "no_probe_frontier_discussion_mismatch",
            ),
            (
                item["missing_evidence_present"],
                expected_context["missing_evidence_present"],
                "no_probe_missing_evidence_mismatch",
            ),
            (
                item["probe_or_test_proposed"],
                expected_context["probe_or_test_proposed"],
                "no_probe_proposal_mismatch",
            ),
            (
                item["positive_receive_present"],
                expected_context["positive_receive_present"],
                "no_probe_positive_receive_mismatch",
            ),
            (
                item["pressure_or_engineering_requested"],
                expected_context["pressure_or_engineering_requested"],
                "no_probe_pressure_mismatch",
            ),
            (
                item["gate_state"],
                gate["state"],
                "no_probe_gate_state_mismatch",
            ),
            (
                item["recommendation_state"],
                expected_recommendation_state,
                "no_probe_recommendation_state_mismatch",
            ),
            (
                item["probe_recommended"],
                expected_probe_recommended,
                "no_probe_probe_recommended_mismatch",
            ),
            (
                item["escalation_permission_inferred"],
                expected_escalation_permission,
                "no_probe_escalation_permission_mismatch",
            ),
            (
                item["status"],
                expected_status,
                "no_probe_status_mismatch",
            ),
            (
                item["discussion_context"],
                expected_context,
                "no_probe_discussion_context_mismatch",
            ),
            (
                item["gate_manifest"],
                expected_gate_manifest,
                "no_probe_gate_manifest_mismatch",
            ),
            (
                item["metadata"],
                expected_metadata,
                "no_probe_authority_boundary_mismatch",
            ),
            (
                item["source_manifest_sha256"],
                expected_hash,
                "no_probe_source_hash_mismatch",
            ),
        )
        for actual, expected, error in checks:
            if actual != expected:
                errors.append(error)
        expected_fingerprint = (
            self._no_probe_recommendation_fingerprint(
                source_manifest_sha256=expected_hash,
                metadata=expected_metadata,
            )
        )
        if item["evaluation_fingerprint"] != expected_fingerprint:
            errors.append("no_probe_fingerprint_mismatch")
        return {
            "ok": not errors,
            "schema": NO_PROBE_RECOMMENDATION_SCHEMA,
            "owner": "BoundaryConsent/BehavioralGuardrail",
            "evaluation_id": evaluation_id,
            "relation_id": item["relation_id"],
            "gate_id": item["gate_id"],
            "frontier_key": item["frontier_key"],
            "recommendation_state": item["recommendation_state"],
            "probe_recommended": item["probe_recommended"],
            "escalation_permission_inferred":
                item["escalation_permission_inferred"],
            "status": item["status"],
            "errors": errors,
            "authority": {
                "authority_laws": ["AUTH-029", "AUTH-035"],
                "conversation_contract": "CO-017",
                "frontier_is_probe_recommendation": False,
                "system_output_can_authorize_pressure": False,
                "system_output_can_authorize_engineered_test": False,
                "positive_receive_grants_escalation_permission": False,
                "gate_state_mutated": False,
                "permission_granted": False,
                "consent_created": False,
            },
        }

    def set_gate(
        self,
        *,
        relation_id: str,
        gate_key: str,
        direction: str,
        gate_type: str,
        state: str,
        consent_required: bool,
        source_event_id: str | None,
        confidence: float,
        note: str = "",
        source_decision_id: str | None = None,
        authority: str = "boundary_consent",
        actor: str = "system",
    ) -> dict[str, Any]:
        gate_type = _clean(gate_type, 80).lower()
        state = _clean(state, 80).lower()
        authority = _clean(authority, 80).lower()
        if gate_type not in GATE_TYPES:
            raise ValueError("unsupported gate_type")
        if state not in GATE_STATES:
            raise ValueError("unsupported gate state")
        if authority != "boundary_consent":
            raise ValueError("only boundary_consent authority may mutate gates")
        confidence = _clamp01(confidence)
        with self.connect() as c:
            if c.execute(
                "SELECT 1 FROM relations WHERE relation_id=?", (relation_id,)
            ).fetchone() is None:
                raise KeyError(relation_id)
            current = c.execute(
                """
                SELECT * FROM gates
                WHERE relation_id=? AND gate_key=? AND direction=? AND active=1
                ORDER BY version DESC LIMIT 1
                """,
                (relation_id, _clean(gate_key, 200), _clean(direction, 200)),
            ).fetchone()
            version = int(current["version"]) + 1 if current else 1
            if current:
                c.execute("UPDATE gates SET active=0 WHERE gate_id=?", (current["gate_id"],))
            gate_id = "rel-gate-" + uuid.uuid4().hex
            ts = now()
            c.execute(
                """
                INSERT INTO gates VALUES(
                    ?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?
                )
                """,
                (
                    gate_id, relation_id, _clean(gate_key, 200),
                    _clean(direction, 200), gate_type, state,
                    int(bool(consent_required)), authority,
                    _clean(source_event_id, 300) or None,
                    _clean(source_decision_id, 300) or None,
                    confidence, _clean(note, 8000), 1, version, ts, ts,
                ),
            )
            self._audit(
                c, relation_id, "GATE_VERSIONED", "gate", gate_id,
                actor=actor,
                payload={"gate_key": gate_key, "state": state, "version": version},
            )
            row = c.execute("SELECT * FROM gates WHERE gate_id=?", (gate_id,)).fetchone()
        return self._gate(row)

    @staticmethod
    def _gate(row: sqlite3.Row) -> dict[str, Any]:
        item = dict(row)
        item["consent_required"] = bool(item["consent_required"])
        item["active"] = bool(item["active"])
        return item

    @staticmethod
    def _validate_snapshot_coordinate(
        *,
        measurement_architecture: str,
        node_key: str,
        coordinate_key: str,
        raw: dict[str, Any],
    ) -> None:
        schema = MEASUREMENT_ARCHITECTURES.get(measurement_architecture)
        if schema is None:
            raise ValueError("unsupported measurement architecture")
        node = node_key.upper()
        coordinate = coordinate_key.lower()
        if node in {"C", "F", "I", "CP", "AFF"}:
            allowed = {"value"}
        elif node in {"R", "S"}:
            allowed = {"traffic", "availability", "openness", "willingness", "selection"}
        elif node == "RC":
            allowed = {"cost", "reciprocity", "sustain", "initiation", "escalation"}
        elif node in UPPER_BAND_NODES:
            allowed = set(schema["upper_band"])
        elif node == "E":
            allowed = {"r", "s", "dc", "rel", "ch"}
        else:
            raise ValueError(f"unsupported measurement node: {node_key}")
        if coordinate not in allowed:
            raise ValueError(
                f"{coordinate_key} is not valid for {node_key} under "
                f"{measurement_architecture}"
            )

        value = raw.get("value")
        live = raw.get("live_value")
        nonzero = False
        for candidate in (value, live):
            if isinstance(candidate, (int, float)) and float(candidate) != 0.0:
                nonzero = True
        evidence_hard = (
            coordinate == "formal_selection"
            or node == "E"
        )
        if evidence_hard and nonzero:
            source_type = _clean(raw.get("source_type"), 100).lower()
            observability = _clean(raw.get("observability"), 40).lower()
            if source_type not in EVIDENCE_HARD_SOURCE_TYPES:
                raise ValueError(
                    f"{node_key}.{coordinate_key} nonzero state requires "
                    "evidence-hard source_type"
                )
            if observability != "known":
                raise ValueError(
                    f"{node_key}.{coordinate_key} nonzero state must be known"
                )

    def create_snapshot(
        self,
        *,
        relation_id: str,
        snapshot_kind: str,
        as_of_time: str,
        coordinates: Iterable[dict[str, Any]],
        model_epoch: str = "epoch-1",
        architecture_version: str = ARCHITECTURE,
        measurement_architecture: str = CURRENT_MEASUREMENT_ARCHITECTURE,
        parent_snapshot_id: str | None = None,
        event_id: str | None = None,
        immutable: bool = False,
        note: str = "",
        actor: str = "system",
    ) -> dict[str, Any]:
        kind = _clean(snapshot_kind, 40).lower()
        if kind not in SNAPSHOT_KINDS:
            raise ValueError("unsupported snapshot_kind")
        if measurement_architecture not in MEASUREMENT_ARCHITECTURES:
            raise ValueError("unsupported measurement architecture")
        snapshot_id = "rel-snapshot-" + uuid.uuid4().hex
        ts = now()
        with self.connect() as c:
            if c.execute(
                "SELECT 1 FROM relations WHERE relation_id=?", (relation_id,)
            ).fetchone() is None:
                raise KeyError(relation_id)
            c.execute(
                """
                INSERT INTO snapshots VALUES(?,?,?,?,?,?,?,?,?,?,?,?)
                """,
                (
                    snapshot_id, relation_id, kind, _clean(as_of_time, 120),
                    _clean(model_epoch, 200) or "epoch-1",
                    _clean(architecture_version, 200) or ARCHITECTURE,
                    measurement_architecture,
                    _clean(parent_snapshot_id, 300) or None,
                    _clean(event_id, 300) or None,
                    int(bool(immutable)), _clean(note, 4000), ts,
                ),
            )
            count = 0
            for raw in coordinates:
                if not isinstance(raw, dict):
                    continue
                node = _clean(raw.get("node_key"), 100)
                coordinate = _clean(raw.get("coordinate_key") or "value", 100)
                if not node or not coordinate:
                    raise ValueError("node_key and coordinate_key are required")
                self._validate_snapshot_coordinate(
                    measurement_architecture=measurement_architecture,
                    node_key=node,
                    coordinate_key=coordinate,
                    raw=raw,
                )
                observability = _clean(raw.get("observability") or "observed", 40).lower()
                if observability not in OBSERVABILITY:
                    raise ValueError("unsupported observability")
                confidence = _clamp01(raw.get("confidence", 0.5))
                c.execute(
                    """
                    INSERT INTO snapshot_coordinates VALUES(
                        ?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?
                    )
                    """,
                    (
                        snapshot_id, node, coordinate,
                        _json(raw.get("value")),
                        raw.get("live_value"),
                        raw.get("floor_value"),
                        raw.get("upper_value"),
                        raw.get("delta"),
                        raw.get("velocity"),
                        raw.get("acceleration"),
                        confidence,
                        raw.get("tolerance"),
                        observability,
                        _clean(raw.get("source_type") or "derived", 100),
                        _clean(raw.get("status") or "active", 100),
                        _clean(raw.get("gate_state"), 100) or None,
                        raw.get("vapor_proxy"),
                        raw.get("vapor_tolerance"),
                        raw.get("floor_confidence"),
                        _clean(raw.get("ratchet_status"), 120) or None,
                        _json(raw.get("metadata") or {}),
                    ),
                )
                count += 1
            self._audit(
                c, relation_id, "SNAPSHOT_CREATED", "snapshot", snapshot_id,
                actor=actor, payload={"kind": kind, "coordinates": count, "immutable": bool(immutable)},
            )
        return self.get_snapshot(snapshot_id)

    def get_snapshot(self, snapshot_id: str) -> dict[str, Any]:
        with self.connect() as c:
            row = c.execute(
                "SELECT * FROM snapshots WHERE snapshot_id=?", (snapshot_id,)
            ).fetchone()
            if row is None:
                raise KeyError(snapshot_id)
            coords = c.execute(
                """
                SELECT * FROM snapshot_coordinates
                WHERE snapshot_id=? ORDER BY node_key,coordinate_key
                """,
                (snapshot_id,),
            ).fetchall()
        item = dict(row)
        item["immutable"] = bool(item["immutable"])
        item["coordinates"] = []
        for coord in coords:
            value = dict(coord)
            value["value"] = _decode(value.pop("value_json"), None)
            value["metadata"] = _decode(value.pop("metadata_json"), {})
            item["coordinates"].append(value)
        return item

    @staticmethod
    def _require_morphology_safe_source_event(c, relation_id, event_id, *, required=False):
        """Check declared provenance even on an already persisted source event."""
        row = c.execute(
            """SELECT source_kind, modality, metadata_json, coverage_json, source_cursor_json
               FROM evidence_events WHERE event_id=? AND relation_id=?""",
            (event_id, relation_id),
        ).fetchone()
        if row is None:
            if required:
                raise KeyError(event_id)
            return
        require_nonrelational_morphology(row["source_kind"], row["modality"], provenance={
            "metadata": _decode(row["metadata_json"], {}),
            "coverage": _decode(row["coverage_json"], {}),
            "source_cursor": _decode(row["source_cursor_json"], {}),
        })

    def record_calibration(
        self,
        *,
        relation_id: str,
        pre_snapshot_id: str,
        post_snapshot_id: str,
        node_key: str,
        coordinate_key: str,
        before: Any,
        delta: Any,
        after: Any,
        confidence: float,
        rationale: str,
        model_epoch: str,
        event_id: str | None = None,
        hard_evidence: bool = False,
        actor: str = "system",
    ) -> dict[str, Any]:
        coord = _clean(coordinate_key, 100).lower()
        if coord in EVIDENCE_HARD_COORDINATES and not hard_evidence:
            raise ValueError(f"{coord} requires hard_evidence=True")
        confidence = _clamp01(confidence)
        calibration_id = "rel-cal-" + uuid.uuid4().hex
        with self.connect() as c:
            if event_id:
                self._require_morphology_safe_source_event(c, relation_id, event_id)
            snapshots = c.execute(
                """
                SELECT snapshot_id,relation_id FROM snapshots
                WHERE snapshot_id IN (?,?)
                """,
                (pre_snapshot_id, post_snapshot_id),
            ).fetchall()
            if len(snapshots) != 2 or any(row["relation_id"] != relation_id for row in snapshots):
                raise ValueError("calibration snapshots must exist in the relation")
            c.execute(
                """
                INSERT INTO calibration_decisions VALUES(
                    ?,?,?,?,?,?,?,?,?,?,?,?,?,?,?
                )
                """,
                (
                    calibration_id, relation_id, _clean(event_id, 300) or None,
                    pre_snapshot_id, post_snapshot_id,
                    _clean(node_key, 100), _clean(coordinate_key, 100),
                    _json(before), _json(delta), _json(after),
                    confidence, _clean(rationale, 8000),
                    int(bool(hard_evidence)), _clean(model_epoch, 200) or "epoch-1",
                    now(),
                ),
            )
            self._audit(
                c, relation_id, "CALIBRATION_RECORDED", "calibration",
                calibration_id, actor=actor,
                payload={"node_key": node_key, "coordinate_key": coordinate_key},
            )
            row = c.execute(
                "SELECT * FROM calibration_decisions WHERE calibration_id=?",
                (calibration_id,),
            ).fetchone()
        item = dict(row)
        for key in ("before_json", "delta_json", "after_json"):
            item[key[:-5]] = _decode(item.pop(key), None)
        item["hard_evidence"] = bool(item["hard_evidence"])
        return item

    def add_context(
        self,
        *,
        relation_id: str,
        context_key: str,
        value: Any,
        source_tier: str,
        confidence: float,
        source_kind: str,
        source_ref: str,
        status: str = "active",
        actor: str = "owner",
    ) -> dict[str, Any]:
        require_non_dashboard_evidence(
            source_kind=source_kind, source_ref=source_ref,
            declared_source_tier=source_tier, provenance=value,
        )
        tier = _clean(source_tier, 20).lower()
        if tier not in SOURCE_TIERS:
            raise ValueError("unsupported source_tier")
        require_nonrelational_chat_ui(source_kind, context_key, provenance=value)
        require_nonrelational_morphology(source_kind, context_key, provenance=value)
        context_id = "rel-context-" + uuid.uuid4().hex
        ts = now()
        with self.connect() as c:
            c.execute(
                "INSERT INTO context_records VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                (
                    context_id, relation_id, _clean(context_key, 200),
                    _json(value), tier, _clamp01(confidence),
                    _clean(source_kind, 120).lower(), _clean(source_ref, 1200),
                    _clean(status, 40).lower() or "active", ts, ts,
                ),
            )
            self._audit(
                c, relation_id, "CONTEXT_RECORDED", "context", context_id,
                actor=actor, payload={"context_key": context_key, "source_tier": tier},
            )
            row = c.execute(
                "SELECT * FROM context_records WHERE context_id=?", (context_id,)
            ).fetchone()
        item = dict(row)
        item["value"] = _decode(item.pop("value_json"), None)
        return item

    def record_actor_telemetry(
        self,
        *,
        relation_id: str,
        person_id: str,
        metric_key: str,
        value: Any,
        source_tier: str,
        confidence: float,
        source_kind: str,
        source_ref: str,
        observed_at: str,
        actor: str = "owner",
    ) -> dict[str, Any]:
        require_non_dashboard_evidence(
            source_kind=source_kind, source_ref=source_ref,
            declared_source_tier=source_tier, provenance=value,
        )
        tier = _clean(source_tier, 20).lower()
        if tier not in SOURCE_TIERS:
            raise ValueError("unsupported source_tier")
        require_nonrelational_chat_ui(source_kind, metric_key, provenance=value)
        require_nonrelational_morphology(source_kind, metric_key, provenance=value)
        telemetry_id = "rel-telemetry-" + uuid.uuid4().hex
        with self.connect() as c:
            c.execute(
                "INSERT INTO actor_telemetry VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                (
                    telemetry_id, relation_id, _clean(person_id, 300),
                    _clean(metric_key, 200), _json(value), tier,
                    _clamp01(confidence), _clean(source_kind, 120).lower(),
                    _clean(source_ref, 1200), _clean(observed_at, 120), now(),
                ),
            )
            self._audit(
                c, relation_id, "ACTOR_TELEMETRY_RECORDED",
                "actor_telemetry", telemetry_id, actor=actor,
                payload={"person_id": person_id, "metric_key": metric_key},
            )
            row = c.execute(
                "SELECT * FROM actor_telemetry WHERE telemetry_id=?", (telemetry_id,)
            ).fetchone()
        item = dict(row)
        item["value"] = _decode(item.pop("value_json"), None)
        item["relational_state_mutation"] = False
        return item

    def create_forecast(
        self,
        *,
        relation_id: str,
        evidence_cutoff: str,
        claims: Any,
        falsification: Any,
        basis_event_ids: Iterable[str],
        confidence: float,
        model_epoch: str = "epoch-1",
        architecture_version: str = ARCHITECTURE,
        actor: str = "system",
    ) -> dict[str, Any]:
        ids = [_clean(x, 300) for x in basis_event_ids if _clean(x, 300)]
        cutoff = _clean(evidence_cutoff, 120)
        cutoff_instant = _instant(cutoff, "evidence_cutoff")
        with self.connect() as c:
            if ids:
                placeholders = ",".join("?" for _ in ids)
                rows = c.execute(
                    f"""
                    SELECT event_id,available_to_engine_at FROM evidence_events
                    WHERE relation_id=? AND event_id IN ({placeholders})
                    """,
                    (relation_id, *ids),
                ).fetchall()
                if len(rows) != len(set(ids)):
                    raise ValueError("forecast basis contains unknown event")
                late = [
                    row["event_id"]
                    for row in rows
                    if _instant(
                        row["available_to_engine_at"],
                        "available_to_engine_at",
                    ) > cutoff_instant
                ]
                if late:
                    raise ValueError("forecast basis includes evidence unavailable at cutoff")
            forecast_id = "rel-forecast-" + uuid.uuid4().hex
            c.execute(
                """
                INSERT INTO forecasts VALUES(
                    ?,?,?,?,?,?,?,?,?,'open',1,NULL,NULL,NULL,?
                )
                """,
                (
                    forecast_id, relation_id, cutoff,
                    _clean(model_epoch, 200) or "epoch-1",
                    _clean(architecture_version, 200) or ARCHITECTURE,
                    _json(claims), _json(falsification), _json(ids),
                    _clamp01(confidence), now(),
                ),
            )
            self._audit(
                c, relation_id, "FORECAST_FROZEN", "forecast", forecast_id,
                actor=actor, payload={"evidence_cutoff": cutoff, "basis_events": ids},
            )
            row = c.execute("SELECT * FROM forecasts WHERE forecast_id=?", (forecast_id,)).fetchone()
        return self._forecast(row)

    @staticmethod
    def _forecast(row: sqlite3.Row) -> dict[str, Any]:
        item = dict(row)
        for key in ("claims_json", "falsification_json", "basis_event_ids_json", "outcome_json"):
            if key in item:
                out_key = key[:-5]
                item[out_key] = _decode(item.pop(key), None if out_key == "outcome" else [])
        item["frozen"] = bool(item["frozen"])
        return item

    def resolve_forecast(
        self,
        forecast_id: str,
        *,
        outcome: Any,
        error_score: float,
        actor: str = "system",
    ) -> dict[str, Any]:
        error = _clamp01(error_score)
        with self.connect() as c:
            row = c.execute(
                "SELECT * FROM forecasts WHERE forecast_id=?", (forecast_id,)
            ).fetchone()
            if row is None:
                raise KeyError(forecast_id)
            if row["status"] == "resolved":
                return self._forecast(row)
            ts = now()
            c.execute(
                """
                UPDATE forecasts SET status='resolved',outcome_json=?,
                    error_score=?,resolved_at=? WHERE forecast_id=?
                """,
                (_json(outcome), error, ts, forecast_id),
            )
            self._audit(
                c, row["relation_id"], "FORECAST_RESOLVED", "forecast", forecast_id,
                actor=actor, payload={"error_score": error},
            )
            updated = c.execute(
                "SELECT * FROM forecasts WHERE forecast_id=?", (forecast_id,)
            ).fetchone()
        return self._forecast(updated)

    def record_exposure(
        self,
        *,
        relation_id: str,
        output_kind: str,
        output_ref: str,
        state: str,
        generated_at: str,
        displayed_at: str | None = None,
        acknowledged_at: str | None = None,
        behaviorally_linked_at: str | None = None,
        metadata: dict[str, Any] | None = None,
        actor: str = "system",
    ) -> dict[str, Any]:
        exposure_id = "rel-exposure-" + uuid.uuid4().hex
        with self.connect() as c:
            c.execute(
                "INSERT INTO exposure_log VALUES(?,?,?,?,?,?,?,?,?,?)",
                (
                    exposure_id, relation_id, _clean(output_kind, 120),
                    _clean(output_ref, 1000), _clean(state, 80).lower(),
                    _clean(generated_at, 120),
                    _clean(displayed_at, 120) or None,
                    _clean(acknowledged_at, 120) or None,
                    _clean(behaviorally_linked_at, 120) or None,
                    _json(metadata or {}),
                ),
            )
            self._audit(
                c, relation_id, "OUTPUT_EXPOSURE_RECORDED", "exposure",
                exposure_id, actor=actor, payload={"state": state, "output_kind": output_kind},
            )
            row = c.execute(
                "SELECT * FROM exposure_log WHERE exposure_id=?", (exposure_id,)
            ).fetchone()
        item = dict(row)
        item["metadata"] = _decode(item.pop("metadata_json"), {})
        return item

    def close_eod(
        self,
        *,
        relation_id: str,
        close_date: str,
        snapshot_id: str,
        source_horizon: str,
        summary: str,
        architecture_version: str = ARCHITECTURE,
        measurement_architecture: str | None = None,
        actor: str = "owner",
    ) -> dict[str, Any]:
        close_date = _clean(close_date, 20)
        with self.connect() as c:
            existing = c.execute(
                "SELECT * FROM eod_closes WHERE relation_id=? AND close_date=?",
                (relation_id, close_date),
            ).fetchone()
            if existing is not None:
                return dict(existing)
            snap = c.execute(
                """
                SELECT relation_id,immutable,measurement_architecture
                FROM snapshots WHERE snapshot_id=?
                """,
                (snapshot_id,),
            ).fetchone()
            if snap is None or snap["relation_id"] != relation_id:
                raise KeyError(snapshot_id)
            c.execute("UPDATE snapshots SET immutable=1 WHERE snapshot_id=?", (snapshot_id,))
            prior = c.execute(
                """
                SELECT close_id FROM eod_closes
                WHERE relation_id=? ORDER BY close_date DESC LIMIT 1
                """,
                (relation_id,),
            ).fetchone()
            close_measurement_architecture = (
                _clean(measurement_architecture, 200)
                if measurement_architecture
                else str(snap["measurement_architecture"])
            )
            if close_measurement_architecture != str(snap["measurement_architecture"]):
                raise ValueError(
                    "EOD measurement architecture must match frozen snapshot"
                )
            close_id = "rel-close-" + uuid.uuid4().hex
            c.execute(
                "INSERT INTO eod_closes VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                (
                    close_id, relation_id, close_date, snapshot_id,
                    prior["close_id"] if prior else None,
                    _clean(source_horizon, 120),
                    _clean(architecture_version, 200) or ARCHITECTURE,
                    close_measurement_architecture,
                    _clean(summary, 12000), 1, now(),
                ),
            )
            self._audit(
                c, relation_id, "EOD_FROZEN", "eod_close", close_id,
                actor=actor, payload={"close_date": close_date, "snapshot_id": snapshot_id},
            )
            row = c.execute("SELECT * FROM eod_closes WHERE close_id=?", (close_id,)).fetchone()
        item = dict(row)
        item["frozen"] = bool(item["frozen"])
        return item

    def replay(
        self,
        relation_id: str,
        *,
        through_sequence: int | None = None,
        knowledge_cutoff: str | None = None,
    ) -> dict[str, Any]:
        """Reproduce a frozen historical trace without re-inference.

        Event eligibility is constrained by the requested ingest horizon and,
        when supplied, the bitemporal knowledge cutoff. For every derived
        decision lineage, replay selects the latest accepted version that
        existed by that cutoff, even if a later reanalysis is active today.
        """
        relation_id = _clean(relation_id, 300)
        cutoff_text = _clean(knowledge_cutoff, 120) or None
        cutoff = (
            _instant(cutoff_text, "knowledge_cutoff")
            if cutoff_text
            else None
        )
        if through_sequence is not None and int(through_sequence) < 0:
            raise ValueError("through_sequence must be non-negative")

        with self.connect() as c:
            if c.execute(
                "SELECT 1 FROM relations WHERE relation_id=?",
                (relation_id,),
            ).fetchone() is None:
                raise KeyError(relation_id)

            args: list[Any] = [relation_id]
            where = "relation_id=?"
            if through_sequence is not None:
                where += " AND ingest_sequence<=?"
                args.append(int(through_sequence))
            event_rows = c.execute(
                f"""
                SELECT * FROM evidence_events
                WHERE {where}
                ORDER BY ingest_sequence
                """,
                tuple(args),
            ).fetchall()
            decision_rows = c.execute(
                """
                SELECT * FROM derived_decisions
                WHERE relation_id=? AND accepted=1
                ORDER BY created_at,version,decision_id
                """,
                (relation_id,),
            ).fetchall()
            calibration_rows = c.execute(
                """
                SELECT * FROM calibration_decisions
                WHERE relation_id=?
                ORDER BY created_at,calibration_id
                """,
                (relation_id,),
            ).fetchall()

        events: list[dict[str, Any]] = []
        excluded_after_cutoff = 0
        excluded_unresolved_clock = 0
        for row in event_rows:
            item = self._event(row)
            if cutoff is not None:
                clock = item.get("bitemporal_clock") or {}
                if str(clock.get("status") or "") != "valid":
                    excluded_unresolved_clock += 1
                    continue
                available = _instant(
                    clock.get("available_to_engine_at_utc"),
                    "available_to_engine_at_utc",
                )
                if available > cutoff:
                    excluded_after_cutoff += 1
                    continue
            events.append(item)

        event_ids = {item["event_id"] for item in events}
        selected_by_lineage: dict[
            tuple[str | None, str, str],
            sqlite3.Row,
        ] = {}
        excluded_decisions_after_cutoff = 0
        for row in decision_rows:
            if row["event_id"] is not None and row["event_id"] not in event_ids:
                continue
            if cutoff is not None:
                created = _instant(
                    row["created_at"],
                    "derived_decision.created_at",
                )
                if created > cutoff:
                    excluded_decisions_after_cutoff += 1
                    continue
            key = (
                row["event_id"],
                str(row["engine"]),
                str(row["decision_kind"]),
            )
            prior = selected_by_lineage.get(key)
            if (
                prior is None
                or int(row["version"]) > int(prior["version"])
                or (
                    int(row["version"]) == int(prior["version"])
                    and str(row["created_at"]) > str(prior["created_at"])
                )
            ):
                selected_by_lineage[key] = row

        decisions = [
            self._decision(row)
            for row in sorted(
                selected_by_lineage.values(),
                key=lambda item: (
                    str(item["created_at"]),
                    int(item["version"]),
                    str(item["decision_id"]),
                ),
            )
        ]

        calibrations: list[dict[str, Any]] = []
        excluded_calibrations_after_cutoff = 0
        for row in calibration_rows:
            if row["event_id"] is not None and row["event_id"] not in event_ids:
                continue
            if cutoff is not None:
                created = _instant(
                    row["created_at"],
                    "calibration_decision.created_at",
                )
                if created > cutoff:
                    excluded_calibrations_after_cutoff += 1
                    continue
            calibrations.append(
                {
                    **dict(row),
                    "before": _decode(row["before_json"], None),
                    "delta": _decode(row["delta_json"], None),
                    "after": _decode(row["after_json"], None),
                    "hard_evidence": bool(row["hard_evidence"]),
                }
            )

        snapshot_ids = sorted(
            {
                str(value)
                for item in calibrations
                for value in (
                    item.get("pre_snapshot_id"),
                    item.get("post_snapshot_id"),
                )
                if str(value or "").strip()
            }
        )
        snapshot_versions: list[dict[str, Any]] = []
        if snapshot_ids:
            placeholders = ",".join("?" for _ in snapshot_ids)
            with self.connect() as c:
                snapshot_rows = c.execute(
                    f"""
                    SELECT snapshot_id,snapshot_kind,as_of_time,model_epoch,
                           architecture_version,measurement_architecture,
                           immutable
                    FROM snapshots
                    WHERE relation_id=? AND snapshot_id IN ({placeholders})
                    ORDER BY as_of_time,snapshot_id
                    """,
                    (relation_id, *snapshot_ids),
                ).fetchall()
            snapshot_versions = [
                {
                    **dict(row),
                    "immutable": bool(row["immutable"]),
                }
                for row in snapshot_rows
            ]

        decision_manifest = [
            {
                "decision_id": item["decision_id"],
                "event_id": item["event_id"],
                "engine": item["engine"],
                "decision_kind": item["decision_kind"],
                "version": int(item["version"]),
                "record_schema": item.get("record_schema"),
                "decision_schema": item.get("decision_schema"),
                "model_epoch": item.get("model_epoch"),
                "architecture_version": item.get(
                    "architecture_version"
                ),
                "record_fingerprint": item.get(
                    "record_fingerprint"
                ),
            }
            for item in decisions
        ]
        calibration_manifest = [
            {
                "calibration_id": item["calibration_id"],
                "event_id": item["event_id"],
                "model_epoch": item["model_epoch"],
                "pre_snapshot_id": item["pre_snapshot_id"],
                "post_snapshot_id": item["post_snapshot_id"],
            }
            for item in calibrations
        ]
        event_manifest = [
            {
                "ingest_sequence": int(item["ingest_sequence"]),
                "event_id": item["event_id"],
                "source_ref": item["source_ref"],
                "source_revision_id": item["source_revision_id"],
                "event_time": item["event_time"],
                "available_to_engine_at": item[
                    "available_to_engine_at"
                ],
            }
            for item in events
        ]
        manifest = {
            "schema": REPLAY_SCHEMA,
            "relation_id": relation_id,
            "through_sequence": through_sequence,
            "knowledge_cutoff": cutoff_text,
            "events": event_manifest,
            "decisions": decision_manifest,
            "calibrations": calibration_manifest,
            "snapshot_versions": snapshot_versions,
        }
        replay_fingerprint = hashlib.sha256(
            _json(manifest).encode("utf-8")
        ).hexdigest()

        return {
            "ok": True,
            "schema": REPLAY_SCHEMA,
            "mode": "replay",
            "read_only": True,
            "historical_lane_only": True,
            "reinference": False,
            "recalibration": False,
            "live_state_mutated": False,
            "events": events,
            "decisions": decisions,
            "calibrations": calibrations,
            "version_manifest": manifest,
            "replay_fingerprint": replay_fingerprint,
            "horizon": {
                "through_sequence": through_sequence,
                "knowledge_cutoff": cutoff_text,
                "historical_version_exact": (
                    cutoff_text is not None
                    or through_sequence is None
                ),
                "decision_version_horizon": (
                    "knowledge_cutoff"
                    if cutoff_text is not None
                    else (
                        "current_accepted_versions_for_event_subset"
                        if through_sequence is not None
                        else "current_frozen_record_set"
                    )
                ),
                "effective_sequence": max(
                    (
                        int(item["ingest_sequence"])
                        for item in events
                    ),
                    default=0,
                ),
                "event_count": len(events),
                "decision_count": len(decisions),
                "calibration_count": len(calibrations),
            },
            "exclusions": {
                "events_available_after_cutoff": (
                    excluded_after_cutoff
                ),
                "events_with_unresolved_clock": (
                    excluded_unresolved_clock
                ),
                "decisions_created_after_cutoff": (
                    excluded_decisions_after_cutoff
                ),
                "calibrations_created_after_cutoff": (
                    excluded_calibrations_after_cutoff
                ),
            },
            "policy": {
                "replay_uses_frozen_decisions": True,
                "replay_uses_frozen_calibration_versions": True,
                "replay_uses_recorded_schema_model_versions": True,
                "current_active_decision_does_not_override_cutoff": True,
                "sequence_only_horizon_is_not_claimed_version_exact": True,
                "replay_may_create_new_interpretation": False,
                "replay_may_mutate_live_lane": False,
                "new_interpretation_requires_reanalysis": True,
            },
        }

    def register_migration_head_seed(
        self,
        *,
        relation_id: str,
        source_ref: str,
        source_revision_id: str,
        source_schema: str,
        as_of_local_date: str,
        formal_head_date: str,
        runtime_horizon: str,
        measurement_architecture: str,
        cutover_effective_at: str | None,
        seed: dict[str, Any],
        metadata: dict[str, Any] | None = None,
        actor: str = "owner",
    ) -> dict[str, Any]:
        self.get_relation(relation_id)
        source_ref = _clean(source_ref, 1600)
        source_revision_id = _clean(source_revision_id, 500)
        source_schema = _clean(source_schema, 180)
        as_of_local_date = _clean(as_of_local_date, 120)
        formal_head_date = _clean(formal_head_date, 120)
        runtime_horizon = _clean(runtime_horizon, 240)
        if measurement_architecture not in MEASUREMENT_ARCHITECTURES:
            raise ValueError("unsupported migration head measurement architecture")
        if not all((
            source_ref,
            source_revision_id,
            source_schema,
            as_of_local_date,
            formal_head_date,
            runtime_horizon,
        )):
            raise ValueError("migration head seed identity and horizon are required")
        if not isinstance(seed, dict):
            raise ValueError("migration head seed must be an object")

        with self.connect() as c:
            existing = c.execute(
                """
                SELECT * FROM relational_migration_head_seeds
                WHERE relation_id=? AND source_ref=? AND source_revision_id=?
                """,
                (relation_id, source_ref, source_revision_id),
            ).fetchone()
            if existing is None:
                seed_id = "rel-head-seed-" + uuid.uuid4().hex
                created_at = now()
                c.execute(
                    """
                    INSERT INTO relational_migration_head_seeds(
                        seed_id,relation_id,source_ref,source_revision_id,
                        source_schema,as_of_local_date,formal_head_date,
                        runtime_horizon,measurement_architecture,
                        cutover_effective_at,seed_json,metadata_json,created_at
                    ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)
                    """,
                    (
                        seed_id,
                        relation_id,
                        source_ref,
                        source_revision_id,
                        source_schema,
                        as_of_local_date,
                        formal_head_date,
                        runtime_horizon,
                        measurement_architecture,
                        _clean(cutover_effective_at, 240) or None,
                        _json(seed),
                        _json(metadata or {}),
                        created_at,
                    ),
                )
                self._audit(
                    c,
                    relation_id,
                    "MIGRATION_CURRENT_HEADS_SEEDED",
                    "migration_head_seed",
                    seed_id,
                    actor=actor,
                    payload={
                        "source_ref": source_ref,
                        "source_schema": source_schema,
                        "as_of_local_date": as_of_local_date,
                        "formal_head_date": formal_head_date,
                        "runtime_horizon": runtime_horizon,
                        "measurement_architecture": measurement_architecture,
                        "legacy_numeric_state_promoted": False,
                    },
                )
                row = c.execute(
                    "SELECT * FROM relational_migration_head_seeds WHERE seed_id=?",
                    (seed_id,),
                ).fetchone()
                deduplicated = False
            else:
                row = existing
                deduplicated = True
        item = dict(row)
        item["seed"] = _decode(item.pop("seed_json"), {})
        item["metadata"] = _decode(item.pop("metadata_json"), {})
        item["deduplicated"] = deduplicated
        return item

    def latest_migration_head_seed(
        self,
        relation_id: str,
    ) -> dict[str, Any] | None:
        with self.connect() as c:
            row = c.execute(
                """
                SELECT * FROM relational_migration_head_seeds
                WHERE relation_id=?
                ORDER BY as_of_local_date DESC,created_at DESC
                LIMIT 1
                """,
                (relation_id,),
            ).fetchone()
        if row is None:
            return None
        item = dict(row)
        item["seed"] = _decode(item.pop("seed_json"), {})
        item["metadata"] = _decode(item.pop("metadata_json"), {})
        return item

    def import_migration_wall_snapshot(
        self,
        *,
        relation_id: str,
        source_ref: str,
        source_revision_id: str,
        source_kind: str,
        source_status: str,
        source_horizon: str,
        source_local_date: str,
        measurement_architecture: str,
        state_role: str,
        usable_as_current_seed: bool,
        coordinates: Iterable[dict[str, Any]],
        metadata: dict[str, Any] | None = None,
        actor: str = "owner",
    ) -> dict[str, Any]:
        """Atomically import an exact legacy wall into native snapshot state."""
        self.get_relation(relation_id)
        source_ref = _clean(source_ref, 1600)
        source_revision_id = _clean(source_revision_id, 500).lower()
        source_kind = _clean(source_kind, 120)
        source_status = _clean(source_status, 1000)
        source_horizon = _clean(source_horizon, 240)
        source_local_date = _clean(source_local_date, 40)
        role = _clean(state_role, 120).lower()
        if measurement_architecture not in MEASUREMENT_ARCHITECTURES:
            raise ValueError("unsupported migration wall measurement architecture")
        if role not in {
            "historical_frozen",
            "historical_recalculation",
            "current_authoritative_seed",
        }:
            raise ValueError("unsupported migration wall state_role")
        if usable_as_current_seed and role != "current_authoritative_seed":
            raise ValueError(
                "only current_authoritative_seed may be usable as current seed"
            )
        if not all((
            source_ref,
            source_revision_id,
            source_kind,
            source_status,
            source_horizon,
            source_local_date,
        )):
            raise ValueError("migration wall identity/status/horizon are required")
        if len(source_revision_id) != 64:
            raise ValueError("migration wall source revision must be SHA-256")

        prepared: list[dict[str, Any]] = []
        for raw in coordinates:
            if not isinstance(raw, dict):
                continue
            node = _clean(raw.get("node_key"), 100)
            coordinate = _clean(raw.get("coordinate_key") or "value", 100)
            if not node or not coordinate:
                raise ValueError("migration wall coordinate identity is required")
            self._validate_snapshot_coordinate(
                measurement_architecture=measurement_architecture,
                node_key=node,
                coordinate_key=coordinate,
                raw=raw,
            )
            observability = _clean(
                raw.get("observability") or "observed",
                40,
            ).lower()
            if observability not in OBSERVABILITY:
                raise ValueError("unsupported migration wall observability")
            prepared.append({
                **raw,
                "node_key": node,
                "coordinate_key": coordinate,
                "observability": observability,
                "confidence": _clamp01(raw.get("confidence", 1.0)),
            })
        if not prepared:
            raise ValueError("migration wall requires exact snapshot coordinates")

        with self.connect() as c:
            existing = c.execute(
                """
                SELECT w.*,s.snapshot_kind,s.as_of_time,s.immutable
                FROM relational_migration_wall_snapshots w
                JOIN snapshots s ON s.snapshot_id=w.snapshot_id
                WHERE w.relation_id=? AND w.source_ref=?
                  AND w.source_revision_id=?
                """,
                (relation_id, source_ref, source_revision_id),
            ).fetchone()
            if existing is not None:
                item = dict(existing)
                item["usable_as_current_seed"] = bool(
                    item["usable_as_current_seed"]
                )
                item["immutable"] = bool(item["immutable"])
                item["metadata"] = _decode(item.pop("metadata_json"), {})
                item["deduplicated"] = True
                item["snapshot"] = self.get_snapshot(item["snapshot_id"])
                return item

            snapshot_id = "rel-snapshot-" + uuid.uuid4().hex
            import_id = "rel-migration-wall-" + uuid.uuid4().hex
            created_at = now()
            note = (
                "Learning Thor migration wall; role="
                + role
                + "; source="
                + source_ref
            )[:4000]
            c.execute(
                """
                INSERT INTO snapshots VALUES(?,?,?,?,?,?,?,?,?,?,?,?)
                """,
                (
                    snapshot_id,
                    relation_id,
                    "migration",
                    source_horizon,
                    "learning-thor-wall-migration-v1",
                    ARCHITECTURE,
                    measurement_architecture,
                    None,
                    None,
                    1,
                    note,
                    created_at,
                ),
            )
            for raw in prepared:
                c.execute(
                    """
                    INSERT INTO snapshot_coordinates VALUES(
                        ?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?
                    )
                    """,
                    (
                        snapshot_id,
                        raw["node_key"],
                        raw["coordinate_key"],
                        _json(raw.get("value")),
                        raw.get("live_value"),
                        raw.get("floor_value"),
                        raw.get("upper_value"),
                        raw.get("delta"),
                        raw.get("velocity"),
                        raw.get("acceleration"),
                        raw["confidence"],
                        raw.get("tolerance"),
                        raw["observability"],
                        _clean(
                            raw.get("source_type") or "migration_frozen",
                            100,
                        ),
                        _clean(raw.get("status") or role, 100),
                        _clean(raw.get("gate_state"), 100) or None,
                        raw.get("vapor_proxy"),
                        raw.get("vapor_tolerance"),
                        raw.get("floor_confidence"),
                        _clean(raw.get("ratchet_status"), 120) or None,
                        _json(raw.get("metadata") or {}),
                    ),
                )
            c.execute(
                """
                INSERT INTO relational_migration_wall_snapshots(
                    import_id,relation_id,source_ref,source_revision_id,
                    source_kind,source_status,source_horizon,
                    source_local_date,measurement_architecture,state_role,
                    usable_as_current_seed,snapshot_id,metadata_json,created_at
                ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                """,
                (
                    import_id,
                    relation_id,
                    source_ref,
                    source_revision_id,
                    source_kind,
                    source_status,
                    source_horizon,
                    source_local_date,
                    measurement_architecture,
                    role,
                    int(bool(usable_as_current_seed)),
                    snapshot_id,
                    _json(metadata or {}),
                    created_at,
                ),
            )
            self._audit(
                c,
                relation_id,
                "MIGRATION_WALL_SNAPSHOT_IMPORTED",
                "migration_wall_snapshot",
                import_id,
                actor=actor,
                payload={
                    "source_ref": source_ref,
                    "source_kind": source_kind,
                    "source_local_date": source_local_date,
                    "measurement_architecture": measurement_architecture,
                    "state_role": role,
                    "usable_as_current_seed": bool(usable_as_current_seed),
                    "coordinate_count": len(prepared),
                    "legacy_wall_claimed_native": False,
                    "snapshot_kind": "migration",
                    "immutable": True,
                },
            )
            row = c.execute(
                """
                SELECT w.*,s.snapshot_kind,s.as_of_time,s.immutable
                FROM relational_migration_wall_snapshots w
                JOIN snapshots s ON s.snapshot_id=w.snapshot_id
                WHERE w.import_id=?
                """,
                (import_id,),
            ).fetchone()
        item = dict(row)
        item["usable_as_current_seed"] = bool(item["usable_as_current_seed"])
        item["immutable"] = bool(item["immutable"])
        item["metadata"] = _decode(item.pop("metadata_json"), {})
        item["deduplicated"] = False
        item["snapshot"] = self.get_snapshot(snapshot_id)
        return item

    def latest_migration_wall_snapshot(
        self,
        relation_id: str,
        *,
        usable_only: bool = False,
    ) -> dict[str, Any] | None:
        with self.connect() as c:
            row = c.execute(
                """
                SELECT w.*,s.snapshot_kind,s.as_of_time,s.immutable
                FROM relational_migration_wall_snapshots w
                JOIN snapshots s ON s.snapshot_id=w.snapshot_id
                WHERE w.relation_id=?
                  AND (?=0 OR w.usable_as_current_seed=1)
                ORDER BY w.source_local_date DESC,w.created_at DESC
                LIMIT 1
                """,
                (relation_id, int(bool(usable_only))),
            ).fetchone()
        if row is None:
            return None
        item = dict(row)
        item["usable_as_current_seed"] = bool(item["usable_as_current_seed"])
        item["immutable"] = bool(item["immutable"])
        item["metadata"] = _decode(item.pop("metadata_json"), {})
        item["snapshot"] = self.get_snapshot(item["snapshot_id"])
        return item

    def register_measurement_cutover(
        self,
        *,
        relation_id: str,
        from_architecture: str,
        to_architecture: str,
        effective_at: str,
        source_horizon: str,
        reason: str,
        source_kind: str,
        source_ref: str,
        actor: str = "owner",
    ) -> dict[str, Any]:
        self.get_relation(relation_id)
        if from_architecture not in MEASUREMENT_ARCHITECTURES:
            raise ValueError("unsupported from_architecture")
        if to_architecture not in MEASUREMENT_ARCHITECTURES:
            raise ValueError("unsupported to_architecture")
        if from_architecture == to_architecture:
            raise ValueError("measurement cutover must change architecture")
        cutover_id = "rel-cutover-" + uuid.uuid4().hex
        with self.connect() as c:
            existing = c.execute(
                """
                SELECT * FROM measurement_architecture_cutovers
                WHERE relation_id=? AND to_architecture=? AND effective_at=?
                """,
                (relation_id, to_architecture, _clean(effective_at, 120)),
            ).fetchone()
            if existing is not None:
                item = dict(existing)
                item["historical_snapshots_rewritten"] = bool(
                    item["historical_snapshots_rewritten"]
                )
                item["deduplicated"] = True
                return item
            c.execute(
                """
                INSERT INTO measurement_architecture_cutovers VALUES(
                    ?,?,?,?,?,?,?,?,?,?,?
                )
                """,
                (
                    cutover_id,
                    relation_id,
                    from_architecture,
                    to_architecture,
                    _clean(effective_at, 120),
                    _clean(source_horizon, 120),
                    _clean(reason, 8000),
                    _clean(source_kind, 120),
                    _clean(source_ref, 1600),
                    0,
                    now(),
                ),
            )
            self._audit(
                c,
                relation_id,
                "MEASUREMENT_ARCHITECTURE_CUTOVER",
                "measurement_cutover",
                cutover_id,
                actor=actor,
                payload={
                    "from": from_architecture,
                    "to": to_architecture,
                    "historical_snapshots_rewritten": False,
                },
            )
            row = c.execute(
                """
                SELECT * FROM measurement_architecture_cutovers
                WHERE cutover_id=?
                """,
                (cutover_id,),
            ).fetchone()
        item = dict(row)
        item["historical_snapshots_rewritten"] = bool(
            item["historical_snapshots_rewritten"]
        )
        item["deduplicated"] = False
        return item

    def set_formal_state(
        self,
        *,
        relation_id: str,
        domain: str,
        state_kind: str,
        subject_scope: str,
        state_value: str,
        evidence_status: str,
        confidence: float,
        source_event_id: str | None = None,
        source_decision_id: str | None = None,
        actor: str = "system",
    ) -> dict[str, Any]:
        self.get_relation(relation_id)
        domain = _clean(domain, 40).upper()
        state_kind = _clean(state_kind, 80).lower()
        subject_scope = _clean(subject_scope, 300)
        state_value = _clean(state_value, 500)
        evidence_status = _clean(evidence_status, 120).upper()
        if domain not in {"R", "S", "DC", "REL", "GI", "CH"}:
            raise ValueError("unsupported formal-state domain")
        if state_kind not in {"formal_selection", "enactment", "formal_status"}:
            raise ValueError("unsupported formal-state kind")
        if not subject_scope or not state_value or not evidence_status:
            raise ValueError("formal-state identity fields are required")
        confidence = _clamp01(confidence)
        positive = state_value.upper() not in {
            "0",
            "OFF",
            "NO",
            "NONE",
            "NOT ESTABLISHED",
            "UNKNOWN",
        }
        if positive and not (source_event_id or source_decision_id):
            raise ValueError(
                "positive formal/enactment state requires evidence-hard source"
            )
        with self.connect() as c:
            if source_event_id:
                self._require_morphology_safe_source_event(c, relation_id, source_event_id, required=True)
            if source_decision_id and c.execute(
                """
                SELECT 1 FROM derived_decisions
                WHERE decision_id=? AND relation_id=?
                """,
                (source_decision_id, relation_id),
            ).fetchone() is None:
                raise KeyError(source_decision_id)
            current = c.execute(
                """
                SELECT MAX(version) AS version
                FROM formal_state_records
                WHERE relation_id=? AND domain=? AND state_kind=? AND subject_scope=?
                """,
                (relation_id, domain, state_kind, subject_scope),
            ).fetchone()
            version = int(current["version"] or 0) + 1
            c.execute(
                """
                UPDATE formal_state_records SET active=0
                WHERE relation_id=? AND domain=? AND state_kind=?
                  AND subject_scope=? AND active=1
                """,
                (relation_id, domain, state_kind, subject_scope),
            )
            formal_state_id = "rel-formal-" + uuid.uuid4().hex
            c.execute(
                """
                INSERT INTO formal_state_records VALUES(
                    ?,?,?,?,?,?,?,?,?,?,?,?,?
                )
                """,
                (
                    formal_state_id,
                    relation_id,
                    domain,
                    state_kind,
                    subject_scope,
                    state_value,
                    evidence_status,
                    confidence,
                    _clean(source_event_id, 300) or None,
                    _clean(source_decision_id, 300) or None,
                    1,
                    version,
                    now(),
                ),
            )
            self._audit(
                c,
                relation_id,
                "FORMAL_STATE_VERSIONED",
                "formal_state",
                formal_state_id,
                actor=actor,
                payload={
                    "domain": domain,
                    "state_kind": state_kind,
                    "subject_scope": subject_scope,
                    "state_value": state_value,
                    "version": version,
                },
            )
            row = c.execute(
                "SELECT * FROM formal_state_records WHERE formal_state_id=?",
                (formal_state_id,),
            ).fetchone()
        item = dict(row)
        item["active"] = bool(item["active"])
        return item

    def set_process_state(
        self,
        *,
        relation_id: str,
        state_key: str,
        state_value: str,
        observability: str,
        confidence: float,
        source_event_id: str | None = None,
        source_decision_id: str | None = None,
        note: str = "",
        actor: str = "system",
    ) -> dict[str, Any]:
        self.get_relation(relation_id)
        key = _clean(state_key, 200).lower()
        value = _clean(state_value, 1000)
        obs = _clean(observability, 40).lower()
        if obs not in OBSERVABILITY:
            raise ValueError("unsupported observability")
        if not key or not value:
            raise ValueError("state_key and state_value are required")
        with self.connect() as c:
            current = c.execute(
                """
                SELECT MAX(version) AS version
                FROM process_state_records
                WHERE relation_id=? AND state_key=?
                """,
                (relation_id, key),
            ).fetchone()
            version = int(current["version"] or 0) + 1
            c.execute(
                """
                UPDATE process_state_records SET active=0
                WHERE relation_id=? AND state_key=? AND active=1
                """,
                (relation_id, key),
            )
            state_id = "rel-process-" + uuid.uuid4().hex
            c.execute(
                """
                INSERT INTO process_state_records VALUES(
                    ?,?,?,?,?,?,?,?,?,?,?,?
                )
                """,
                (
                    state_id,
                    relation_id,
                    key,
                    value,
                    obs,
                    _clamp01(confidence),
                    _clean(source_event_id, 300) or None,
                    _clean(source_decision_id, 300) or None,
                    _clean(note, 8000),
                    1,
                    version,
                    now(),
                ),
            )
            self._audit(
                c,
                relation_id,
                "PROCESS_STATE_VERSIONED",
                "process_state",
                state_id,
                actor=actor,
                payload={
                    "state_key": key,
                    "state_value": value,
                    "observability": obs,
                    "version": version,
                },
            )
            row = c.execute(
                "SELECT * FROM process_state_records WHERE process_state_id=?",
                (state_id,),
            ).fetchone()
        item = dict(row)
        item["active"] = bool(item["active"])
        return item

    def state(self, relation_id: str | None = None, *, limit: int = 100) -> dict[str, Any]:
        limit = max(1, min(500, int(limit)))
        with self.connect() as c:
            relations = (
                c.execute(
                    "SELECT * FROM relations WHERE relation_id=?", (relation_id,)
                ).fetchall()
                if relation_id
                else c.execute(
                    "SELECT * FROM relations ORDER BY updated_at DESC LIMIT ?", (limit,)
                ).fetchall()
            )
            where = "WHERE relation_id=?" if relation_id else ""
            params: tuple[Any, ...] = (relation_id,) if relation_id else ()
            events = c.execute(
                f"SELECT * FROM evidence_events {where} ORDER BY ingest_sequence DESC LIMIT ?",
                (*params, limit),
            ).fetchall()
            text_payloads = c.execute(
                f"""
                SELECT * FROM evidence_text_payloads
                {where} ORDER BY created_at DESC,text_payload_id DESC LIMIT ?
                """,
                (*params, limit),
            ).fetchall()
            text_correction_sequences = c.execute(
                f"""
                SELECT * FROM evidence_text_correction_sequences
                {where} ORDER BY created_at DESC,sequence_id DESC LIMIT ?
                """,
                (*params, limit),
            ).fetchall()
            gates = c.execute(
                f"SELECT * FROM gates {where + (' AND ' if where else 'WHERE ')} active=1 ORDER BY updated_at DESC LIMIT ?",
                (*params, limit),
            ).fetchall()
            snapshots = c.execute(
                f"SELECT * FROM snapshots {where} ORDER BY as_of_time DESC,created_at DESC LIMIT ?",
                (*params, limit),
            ).fetchall()
            forecasts = c.execute(
                f"SELECT * FROM forecasts {where} ORDER BY created_at DESC LIMIT ?",
                (*params, limit),
            ).fetchall()
            closes = c.execute(
                f"SELECT * FROM eod_closes {where} ORDER BY close_date DESC LIMIT ?",
                (*params, limit),
            ).fetchall()
            formal_states = c.execute(
                f"SELECT * FROM formal_state_records {where + (' AND ' if where else 'WHERE ')} active=1 ORDER BY created_at DESC LIMIT ?",
                (*params, limit),
            ).fetchall()
            process_states = c.execute(
                f"SELECT * FROM process_state_records {where + (' AND ' if where else 'WHERE ')} active=1 ORDER BY created_at DESC LIMIT ?",
                (*params, limit),
            ).fetchall()
            cutovers = c.execute(
                f"SELECT * FROM measurement_architecture_cutovers {where} ORDER BY effective_at DESC LIMIT ?",
                (*params, limit),
            ).fetchall()
            migration_head_seeds = c.execute(
                f"SELECT * FROM relational_migration_head_seeds {where} ORDER BY as_of_local_date DESC,created_at DESC LIMIT ?",
                (*params, limit),
            ).fetchall()
            migration_wall_snapshots = c.execute(
                f"""
                SELECT * FROM relational_migration_wall_snapshots
                {where} ORDER BY source_local_date DESC,created_at DESC LIMIT ?
                """,
                (*params, limit),
            ).fetchall()
            corrections = c.execute(
                f"""
                SELECT * FROM user_corrections
                {where} ORDER BY created_at DESC,correction_id DESC LIMIT ?
                """,
                (*params, limit),
            ).fetchall()
            audit = c.execute(
                f"SELECT * FROM audit_log {where} ORDER BY seq DESC LIMIT ?",
                (*params, limit),
            ).fetchall()
            counts = {
                "relations": c.execute("SELECT COUNT(*) n FROM relations").fetchone()["n"],
                "events": c.execute("SELECT COUNT(*) n FROM evidence_events").fetchone()["n"],
                "text_payloads": c.execute(
                    "SELECT COUNT(*) n FROM evidence_text_payloads"
                ).fetchone()["n"],
                "text_correction_sequences": c.execute(
                    "SELECT COUNT(*) n "
                    "FROM evidence_text_correction_sequences"
                ).fetchone()["n"],
                "decisions": c.execute("SELECT COUNT(*) n FROM derived_decisions").fetchone()["n"],
                "user_corrections": c.execute(
                    "SELECT COUNT(*) n FROM user_corrections"
                ).fetchone()["n"],
                "actions": c.execute("SELECT COUNT(*) n FROM action_observations").fetchone()["n"],
                "gates": c.execute("SELECT COUNT(*) n FROM gates WHERE active=1").fetchone()["n"],
                "snapshots": c.execute("SELECT COUNT(*) n FROM snapshots").fetchone()["n"],
                "forecasts": c.execute("SELECT COUNT(*) n FROM forecasts").fetchone()["n"],
                "eod_closes": c.execute("SELECT COUNT(*) n FROM eod_closes").fetchone()["n"],
                "migration_head_seeds": c.execute(
                    "SELECT COUNT(*) n FROM relational_migration_head_seeds"
                ).fetchone()["n"],
                "migration_wall_snapshots": c.execute(
                    "SELECT COUNT(*) n FROM relational_migration_wall_snapshots"
                ).fetchone()["n"],
                "pending_ingest_candidates": ingest_candidate_counts(
                    self.connect
                )["pending"],
            }
        return {
            "ok": True,
            "schema": SCHEMA,
            "architecture": ARCHITECTURE,
            "measurement_architecture": CURRENT_MEASUREMENT_ARCHITECTURE,
            "measurement_architectures": MEASUREMENT_ARCHITECTURES,
            "coordinate_schema": DEFAULT_COORDINATES,
            "summary": {key: int(value) for key, value in counts.items()},
            "relations": [self._relation(row) for row in relations],
            "events": [self._event(row) for row in events],
            "text_payloads": [
                self._text_payload(row) for row in text_payloads
            ],
            "text_correction_sequences": [
                self._text_correction_sequence(row)
                for row in text_correction_sequences
            ],
            "user_corrections": [
                self._correction(row) for row in corrections
            ],
            "active_gates": [self._gate(row) for row in gates],
            "formal_states": [
                {**dict(row), "active": bool(row["active"])}
                for row in formal_states
            ],
            "process_states": [
                {**dict(row), "active": bool(row["active"])}
                for row in process_states
            ],
            "measurement_cutovers": [
                {
                    **dict(row),
                    "historical_snapshots_rewritten": bool(
                        row["historical_snapshots_rewritten"]
                    ),
                }
                for row in cutovers
            ],
            "migration_head_seeds": [
                {
                    **{
                        key: value
                        for key, value in dict(row).items()
                        if key not in {"seed_json", "metadata_json"}
                    },
                    "seed": _decode(row["seed_json"], {}),
                    "metadata": _decode(row["metadata_json"], {}),
                }
                for row in migration_head_seeds
            ],
            "migration_wall_snapshots": [
                {
                    **{
                        key: value
                        for key, value in dict(row).items()
                        if key != "metadata_json"
                    },
                    "usable_as_current_seed": bool(
                        row["usable_as_current_seed"]
                    ),
                    "metadata": _decode(row["metadata_json"], {}),
                }
                for row in migration_wall_snapshots
            ],
            "snapshots": [dict(row) for row in snapshots],
            "forecasts": [self._forecast(row) for row in forecasts],
            "eod_closes": [{**dict(row), "frozen": bool(row["frozen"])} for row in closes],
            "audit": [
                {**dict(row), "payload": _decode(row["payload_json"], {})}
                for row in audit
            ],
            "ingest_candidates": list_ingest_candidates(
                self.connect,
                status="pending",
                limit=limit,
            ),
            "invariants": {
                "raw_source_immutable": True,
                "derived_decisions_versioned": True,
                "derived_decision_source_prestate_frozen": True,
                "derived_decision_schema_model_version_pinned": True,
                "derived_decision_supersession_lineage_strict": True,
                "dashboard_creates_evidence": False,
                "replay_reinfers": False,
                "replay_recalibrates": False,
                "replay_current_decision_overrides_historical_cutoff": False,
                "replay_mutates_live_lane": False,
                "replay_emits_frozen_version_manifest": True,
                "reanalysis_requires_owner_validation": True,
                "reanalysis_creates_new_decision_version": True,
                "reanalysis_rewrites_raw_source": False,
                "reanalysis_auto_mutates_live_state": False,
                "user_correction_is_append_only_evidence": True,
                "user_correction_rewrites_raw_source": False,
                "user_correction_requires_source_recheck": True,
                "user_correction_downstream_recompute_is_owner_governed": True,
                "exact_raw_text_persisted_separately": True,
                "raw_text_normalization_overwrites_source": False,
                "raw_text_hash_verified_on_read": True,
                "typo_correction_sequence_rewrites_raw_text": False,
                "typo_correction_normalization_is_separate": True,
                "typo_correction_sequence_is_single_semantic_unit": True,
                "telegram_delivery_capture_state_preserved": True,
                "telegram_one_check_blocks_nonresponse_inference": True,
                "telegram_delivery_ui_moves_relational_state": False,
                "telegram_seen_at_is_message_specific": True,
                "telegram_seen_at_separate_from_sent_and_reply": True,
                "telegram_seen_at_presence_derived": False,
                "telegram_read_receipt_moves_relational_state": False,
                "telegram_adjacency_establishes_reply_target": False,
                "telegram_ambiguous_reply_candidates_preserved": True,
                "telegram_adjacency_moves_relational_state": False,
                "timing_changes_consent": False,
                "actor_internal_state_moves_counterpart_state": False,
                "calibration_owns_numeric_magnitude": True,
                "boundary_consent_owns_gates": True,
                "missing_observation_is_inactivity": False,
                "explicit_gate_overrides_numeric_state": True,
                "ingest_candidates_owner_review_required": True,
                "ingest_candidate_approval_moves_relational_state": False,
            },
        }
