"""Generic V2.2 uncertainty simulator for MSC Relational Calibration.

All priors are relation-specific inputs. This module contains no person-specific
calibration defaults.

Simulation frequencies quantify robustness under a configured model. They are
never probabilities of another person's behavior, consent, desire, reunion,
sexual activity, or relationship outcome.
"""
from __future__ import annotations

import hashlib
import math
import random
from typing import Any

SCHEMA = "MSC-RELATIONAL-SIMULATOR-2.2"
SIMULATION_COUNT_REQUIRED = 1_000_000
THRESHOLD_SAMPLER = "MONOTONIC_RANK_CORRELATED_LATTICE"
SEED_POLICY = "DETERMINISTIC_EVIDENCE_HASH"
REQUIRED_MECHANICS = {
    "observable_response",
    "same_domain_reciprocity",
    "voluntary_sustain",
    "independent_reinitiation",
    "self_generated_escalation",
}
NT_LEVELS = [f"NT{i}" for i in range(8)]


LEGACY_V3_PROTOCOL_ERROR = "MSC-LEGACY-V3-PROTOCOL-EXCLUDED-323"
_LEGACY_V3_PROTOCOL_LABELS = frozenset({
    "lt-nt-3.0", "learning_thor_naughty_test_protocol_v3.0_complete.md",
    "learning_thor_naughty_test_protocol_v3.0_complete",
})


def require_no_legacy_v3_protocol(*labels: Any, provenance: Any = None) -> None:
    """Do not run the superseded private V3.0 protocol through the V2.2 core."""
    def matches(value):
        if not isinstance(value, str):
            return False
        value = value.strip().casefold().replace(chr(92), "/")
        return value.split("#", 1)[0].split("?", 1)[0].rsplit("/", 1)[-1] in _LEGACY_V3_PROTOCOL_LABELS

    stack = [provenance]
    visited = set()
    if any(matches(label) for label in labels):
        raise ValueError(LEGACY_V3_PROTOCOL_ERROR + ": superseded V3.0 protocol cannot execute")
    while stack:
        item = stack.pop()
        if not isinstance(item, dict) or id(item) in visited:
            continue
        visited.add(id(item))
        if any(matches(item.get(key)) for key in (
                "protocol", "protocol_id", "protocol_ref", "source_ref",
                "source_path", "relative_path", "source_name")):
            raise ValueError(LEGACY_V3_PROTOCOL_ERROR + ": superseded V3.0 protocol cannot execute")
        stack.extend(item.get(key) for key in ("payload", "metadata", "provenance", "source_policy"))


LEGACY_V3_BUILD_ERROR = "MSC-LEGACY-V3-BUILD-EXCLUDED-324"
_LEGACY_V3_BUILD_LABELS = frozenset({
    "v3.0-complete", "learning_thor_simulator_v3.0_complete_2026-09-29.md",
    "learning_thor_simulator_v3.0_complete_2026-09-29",
})


def require_no_legacy_v3_build(*labels: Any, provenance: Any = None) -> None:
    """Do not treat a declared superseded simulator build as the current core."""
    def matches(value):
        if not isinstance(value, str):
            return False
        value = value.strip().casefold().replace(chr(92), "/")
        return value.split("#", 1)[0].split("?", 1)[0].rsplit("/", 1)[-1] in _LEGACY_V3_BUILD_LABELS

    if any(matches(label) for label in labels):
        raise ValueError(LEGACY_V3_BUILD_ERROR + ": superseded V3.0 build cannot execute")
    stack = [provenance]
    visited = set()
    while stack:
        item = stack.pop()
        if not isinstance(item, dict) or id(item) in visited:
            continue
        visited.add(id(item))
        if any(matches(item.get(key)) for key in (
                "build", "build_id", "simulator_build", "simulator_version",
                "source_ref", "source_path", "relative_path", "source_name")):
            raise ValueError(LEGACY_V3_BUILD_ERROR + ": superseded V3.0 build cannot execute")
        stack.extend(item.get(key) for key in (
            "payload", "metadata", "provenance", "source_policy", "dependencies"))


LEGACY_V3_RUN_CALIBRATION_ERROR = "MSC-LEGACY-V3-RUN-CALIBRATION-EXCLUDED-326"
_LEGACY_V3_RUN_CALIBRATION_LABELS = frozenset({
    "learning_thor_naughty_test_v3.0_run_local_calibration_2026-09-29.md",
    "learning_thor_naughty_test_v3.0_run_local_calibration_2026-09-29",
})


def require_no_legacy_v3_run_calibration(*labels: Any, provenance: Any = None) -> None:
    """Prevent declared historical run-local calibration from becoming runnable."""
    def matches(value):
        if not isinstance(value, str):
            return False
        value = value.strip().casefold().replace(chr(92), "/")
        return value.split("#", 1)[0].split("?", 1)[0].rsplit("/", 1)[-1] in _LEGACY_V3_RUN_CALIBRATION_LABELS

    if any(matches(label) for label in labels):
        raise ValueError(LEGACY_V3_RUN_CALIBRATION_ERROR + ": legacy run-local calibration cannot become runnable")
    stack = [provenance]
    visited = set()
    while stack:
        item = stack.pop()
        if not isinstance(item, dict) or id(item) in visited:
            continue
        visited.add(id(item))
        if any(matches(item.get(key)) for key in (
                "source_ref", "source_path", "relative_path", "source_name",
                "calibration_ref", "calibration_source")):
            raise ValueError(LEGACY_V3_RUN_CALIBRATION_ERROR + ": legacy run-local calibration cannot become runnable")
        stack.extend(item.get(key) for key in ("payload", "metadata", "provenance", "source_policy"))


LEGACY_V3_MANIFEST_ERROR = "MSC-LEGACY-V3-MANIFEST-NOT-NATIVE-327"
_LEGACY_V3_MANIFEST_LABELS = frozenset({
    "learning_thor_naughty_test_v3.0_run_manifest_2026-09-29.json",
    "learning_thor_naughty_test_v3.0_run_manifest_2026-09-29",
})


def require_no_legacy_v3_manifest(*labels: Any, provenance: Any = None) -> None:
    """A declared legacy manifest cannot supply current execution authority."""
    def matches(value):
        if not isinstance(value, str):
            return False
        value = value.strip().casefold().replace(chr(92), "/")
        return value.split("#", 1)[0].split("?", 1)[0].rsplit("/", 1)[-1] in _LEGACY_V3_MANIFEST_LABELS

    if any(matches(label) for label in labels):
        raise ValueError(LEGACY_V3_MANIFEST_ERROR + ": historical manifest is not native run authority")
    stack = [provenance]
    visited = set()
    while stack:
        item = stack.pop()
        if not isinstance(item, dict) or id(item) in visited:
            continue
        visited.add(id(item))
        if any(matches(item.get(key)) for key in (
                "source_ref", "source_path", "relative_path", "source_name", "manifest_ref")):
            raise ValueError(LEGACY_V3_MANIFEST_ERROR + ": historical manifest is not native run authority")
        stack.extend(item.get(key) for key in ("payload", "metadata", "provenance", "source_policy"))


def summarize_historical_run_manifest(manifest: dict[str, Any]) -> dict[str, Any]:
    """Inspect nonpersonal execution claims without certifying or replaying them.

    No source values other than generic validation flags are emitted. Arithmetic
    consistency is not proof of execution; absent replay is never assumed done.
    """
    if not isinstance(manifest, dict):
        raise ValueError(LEGACY_V3_MANIFEST_ERROR + ": manifest must be an object")
    def positive_int(value):
        return type(value) is int and value > 0

    count, blocks, size = (manifest.get(key) for key in ("simulations", "blocks", "block_size"))
    consistent = all(positive_int(value) for value in (count, blocks, size)) and count == blocks * size
    seed = manifest.get("seed")
    errors = manifest.get("fatal_errors")
    mutation = manifest.get("master_wall_mutated")
    replay = manifest.get("full_raw_timeline_replay")
    return {
        "schema": "MSC-HISTORICAL-RUN-MANIFEST-CLAIMS-1.0",
        "draw_count_arithmetic_consistent": consistent,
        "seed_claim_well_formed": type(seed) is int and seed >= 0,
        "fatal_error_claim_zero": type(errors) is int and errors == 0,
        "zero_mutation_claim": mutation is False,
        "raw_replay_declared_deferred": isinstance(replay, str) and replay.strip().upper() == "DEFERRED",
        "native_execution_verified": False,
        "native_replay_verified": False,
        "native_zero_mutation_verified": False,
        "runnable": False,
        "source_evidence": False,
    }


LEGACY_V3_SUPERSESSION_ERROR = "MSC-LEGACY-V3-SUPERSESSION-NOT-RUNTIME-328"
_LEGACY_V3_SUPERSESSION_SOURCE = "learning_thor_naughty_test_v3.0_supersession_receipt_2026-09-29"


def require_no_legacy_v3_supersession(*labels: Any, provenance: Any = None) -> None:
    """A historical versioning receipt cannot authorize current execution."""
    def matches(value):
        if not isinstance(value, str):
            return False
        value = value.strip().casefold().replace(chr(92), "/")
        basename = value.split("#", 1)[0].split("?", 1)[0].rsplit("/", 1)[-1]
        return basename in {_LEGACY_V3_SUPERSESSION_SOURCE, _LEGACY_V3_SUPERSESSION_SOURCE + ".md"}

    if any(matches(label) for label in labels):
        raise ValueError(LEGACY_V3_SUPERSESSION_ERROR + ": historical supersession is not runtime authority")
    stack = [provenance]
    visited = set()
    while stack:
        item = stack.pop()
        if not isinstance(item, dict) or id(item) in visited:
            continue
        visited.add(id(item))
        if any(matches(item.get(key)) for key in (
                "source_ref", "source_path", "relative_path", "source_name", "receipt_ref")):
            raise ValueError(LEGACY_V3_SUPERSESSION_ERROR + ": historical supersession is not runtime authority")
        stack.extend(item.get(key) for key in ("payload", "metadata", "provenance", "source_policy"))


def summarize_legacy_v3_supersession() -> dict[str, Any]:
    """Historical version lineage only; never a selection of active engines."""
    return {
        "schema": "MSC-HISTORICAL-SIMULATOR-SUPERSESSION-1.0",
        "historical_successor_protocol": "LT-NT-3.0",
        "historical_successor_build": "V3.0-COMPLETE",
        "source_declares_run_executed": False,
        "current_runtime_selected": False,
        "native_execution_verified": False,
        "runnable": False,
        "source_evidence": False,
    }


LEGACY_V3_RECLASSIFICATION_ERROR = "MSC-LEGACY-V3-PROVISIONAL-RUN-NOT-CANONICAL-329"
_LEGACY_V3_RECLASSIFICATION_SOURCE = "learning_thor_naughty_test_v3.0_run_reclassification_receipt"


def require_no_legacy_v3_reclassification(*labels: Any, provenance: Any = None) -> None:
    """Do not use the historical provisional-run receipt as executable input."""
    def matches(value):
        if not isinstance(value, str):
            return False
        value = value.strip().casefold().replace(chr(92), "/")
        basename = value.split("#", 1)[0].split("?", 1)[0].rsplit("/", 1)[-1]
        return basename in {_LEGACY_V3_RECLASSIFICATION_SOURCE, _LEGACY_V3_RECLASSIFICATION_SOURCE + ".md"}

    if any(matches(label) for label in labels):
        raise ValueError(LEGACY_V3_RECLASSIFICATION_ERROR + ": provisional historical receipt is not runtime authority")
    stack = [provenance]
    visited = set()
    while stack:
        item = stack.pop()
        if not isinstance(item, dict) or id(item) in visited:
            continue
        visited.add(id(item))
        if any(matches(item.get(key)) for key in (
                "source_ref", "source_path", "relative_path", "source_name", "receipt_ref")):
            raise ValueError(LEGACY_V3_RECLASSIFICATION_ERROR + ": provisional historical receipt is not runtime authority")
        stack.extend(item.get(key) for key in ("payload", "metadata", "provenance", "source_policy"))


def summarize_legacy_v3_reclassification() -> dict[str, Any]:
    """Represent the source's later classification without editing prior results."""
    return {
        "schema": "MSC-HISTORICAL-SIMULATOR-RECLASSIFICATION-1.0",
        "source_classification": "PROVISIONAL_PRE_TIMELINE_REPLAY_ARCHITECTURE_TEST",
        "source_declares_raw_results_preserved": True,
        "source_declares_full_replay_completed": False,
        "historical_successor_protocol": "LT-NT-3.1",
        "historical_successor_build": "V3.1-COMPLETE",
        "native_execution_verified": False,
        "canonical_native_run": False,
        "runnable": False,
        "source_evidence": False,
    }


V31_PROTOCOL_ERROR = "MSC-V31-DUAL-TIMELINE-PROTOCOL-NOT-IMPLEMENTED-330"
_V31_PROTOCOL_LABELS = frozenset({
    "lt-nt-3.1", "learning_thor_naughty_test_protocol_v3.1_complete.md",
    "learning_thor_naughty_test_protocol_v3.1_complete",
})


def require_no_v31_protocol(*labels: Any, provenance: Any = None) -> None:
    """Fail closed when the declared protocol needs unsupported replay semantics."""
    def matches(value):
        if not isinstance(value, str):
            return False
        value = value.strip().casefold().replace(chr(92), "/")
        return value.split("#", 1)[0].split("?", 1)[0].rsplit("/", 1)[-1] in _V31_PROTOCOL_LABELS

    if any(matches(label) for label in labels):
        raise ValueError(V31_PROTOCOL_ERROR + ": V3.1 replay protocol is not implemented by this core")
    stack = [provenance]
    visited = set()
    while stack:
        item = stack.pop()
        if not isinstance(item, dict) or id(item) in visited:
            continue
        visited.add(id(item))
        if any(matches(item.get(key)) for key in (
                "protocol", "protocol_id", "protocol_ref", "source_ref",
                "source_path", "relative_path", "source_name")):
            raise ValueError(V31_PROTOCOL_ERROR + ": V3.1 replay protocol is not implemented by this core")
        stack.extend(item.get(key) for key in (
            "payload", "metadata", "provenance", "source_policy", "dependencies", "source_manifest"))


def describe_v31_replay_requirements() -> dict[str, Any]:
    """Non-executable protocol metadata; not proof of replay or readiness."""
    return {
        "schema": "MSC-HISTORICAL-V31-PROTOCOL-REQUIREMENTS-1.0",
        "protocol": "LT-NT-3.1",
        "historical_replay_required": True,
        "live_replay_required": True,
        "separate_source_labels_required": True,
        "source_gaps_censored": True,
        "held_out_validation_required": True,
        "replay_before_sampling_required": True,
        "source_declared_required_draws": 1_000_000,
        "native_protocol_implemented": False,
        "native_replay_verified": False,
        "runnable": False,
        "source_evidence": False,
    }


V31_BUILD_ERROR = "MSC-V31-BUILD-NOT-IMPLEMENTED-331"
_V31_BUILD_LABELS = frozenset({
    "v3.1-complete", "learning_thor_simulator_v3.1_complete_2026-09-30.md",
    "learning_thor_simulator_v3.1_complete_2026-09-30",
})


def require_no_v31_build(*labels: Any, provenance: Any = None) -> None:
    """Do not execute a declared unsupported build through the legacy core."""
    def matches(value):
        if not isinstance(value, str):
            return False
        value = value.strip().casefold().replace(chr(92), "/")
        return value.split("#", 1)[0].split("?", 1)[0].rsplit("/", 1)[-1] in _V31_BUILD_LABELS

    if any(matches(label) for label in labels):
        raise ValueError(V31_BUILD_ERROR)
    stack = [provenance]
    visited = set()
    while stack:
        item = stack.pop()
        if not isinstance(item, (dict, list, tuple)) or id(item) in visited:
            continue
        visited.add(id(item))
        if isinstance(item, (list, tuple)):
            stack.extend(item)
            continue
        if any(matches(item.get(key)) for key in (
                "build", "build_id", "simulator_build", "simulator_version",
                "source_ref", "source_path", "relative_path", "source_name")):
            raise ValueError(V31_BUILD_ERROR)
        stack.extend(item.get(key) for key in (
            "payload", "metadata", "provenance", "source_policy", "dependencies", "source_manifest"))


def describe_v31_build_boundary() -> dict[str, Any]:
    """Describe source requirements, not verified native execution."""
    return {
        "build": "V3.1-COMPLETE",
        "source_declared_not_yet_run": True,
        "chronological_replay_required": True,
        "held_out_validation_required": True,
        "manual_route_masses_not_controlling": True,
        "native_build_implemented": False,
        "runnable": False,
        "source_evidence": False,
    }


V31_REPLAY_INTEGRATION_ERROR = "MSC-V31-TIMELINE-REPLAY-NOT-IMPLEMENTED-332"
_V31_REPLAY_INTEGRATION_LABELS = frozenset({
    "lt-nt-timeline-replay-1.0", "learning_thor_naughty_test_timeline_replay_integration_v3.1.md",
    "learning_thor_naughty_test_timeline_replay_integration_v3.1",
})


def require_no_v31_replay_integration(*labels: Any, provenance: Any = None) -> None:
    """Reject declared unsupported replay integration before legacy execution."""
    def matches(value):
        if not isinstance(value, str):
            return False
        value = value.strip().casefold().replace(chr(92), "/")
        return value.split("#", 1)[0].split("?", 1)[0].rsplit("/", 1)[-1] in _V31_REPLAY_INTEGRATION_LABELS

    if any(matches(label) for label in labels):
        raise ValueError(V31_REPLAY_INTEGRATION_ERROR)
    stack = [provenance]
    visited = set()
    while stack:
        item = stack.pop()
        if not isinstance(item, (dict, list, tuple)) or id(item) in visited:
            continue
        visited.add(id(item))
        if isinstance(item, (list, tuple)):
            stack.extend(item)
            continue
        if any(matches(item.get(key)) for key in (
                "integration_id", "timeline_replay", "timeline_replay_id", "replay_id",
                "replay_ref", "source_ref", "source_path", "relative_path", "source_name")):
            raise ValueError(V31_REPLAY_INTEGRATION_ERROR)
        stack.extend(item.get(key) for key in (
            "payload", "metadata", "provenance", "source_policy", "dependencies",
            "source_manifest", "timeline_replay"))


def describe_v31_timeline_replay_boundary() -> dict[str, Any]:
    """Requirements only; no personal timeline or event records are loaded."""
    return {
        "integration_id": "LT-NT-TIMELINE-REPLAY-1.0",
        "chronological_order_required": True,
        "historical_live_isolation_required": True,
        "source_gap_censoring_required": True,
        "gap_is_evidence_of_nonoccurrence": False,
        "manual_route_weights_controlling": False,
        "native_replay_implemented": False,
        "runnable": False,
        "source_evidence": False,
    }


V31_EVENT_REGISTRY_ERROR = "MSC-V31-TIMELINE-REGISTRY-AUTHORITY-EXCLUDED-333"
_V31_EVENT_REGISTRY_LABELS = frozenset({
    "learning_thor_naughty_test_timeline_event_registry_v1.0.csv",
    "learning_thor_naughty_test_timeline_event_registry_v1.0",
    "file_00000000f3d881f5aa645355f34292c9",
})


def require_no_v31_event_registry(*labels: Any, provenance: Any = None) -> None:
    """Do not use a declared private section index as replay or run authority."""
    def matches(value):
        if not isinstance(value, str):
            return False
        value = value.strip().casefold().replace(chr(92), "/")
        return value.split("#", 1)[0].split("?", 1)[0].rsplit("/", 1)[-1] in _V31_EVENT_REGISTRY_LABELS

    if any(matches(label) for label in labels):
        raise ValueError(V31_EVENT_REGISTRY_ERROR)
    stack = [provenance]
    visited = set()
    while stack:
        item = stack.pop()
        if not isinstance(item, (dict, list, tuple)) or id(item) in visited:
            continue
        visited.add(id(item))
        if isinstance(item, (list, tuple)):
            stack.extend(item)
            continue
        if any(matches(item.get(key)) for key in (
                "registry", "registry_ref", "event_registry", "event_registry_ref",
                "source_ref", "source_path", "relative_path", "source_name",
                "source_file", "source_file_id", "file_id")):
            raise ValueError(V31_EVENT_REGISTRY_ERROR)
        stack.extend(item.get(key) for key in (
            "payload", "metadata", "provenance", "source_policy", "dependencies",
            "source_manifest", "registry", "event_registry", "timeline_replay", "sources"))


def describe_v31_event_registry_boundary() -> dict[str, Any]:
    """A section-index contract is not verified event-level evidence."""
    return {
        "artifact_kind": "timeline_section_index",
        "source_row_verification_required": True,
        "section_marker_is_verified_event": False,
        "mention_is_evidence_of_occurrence": False,
        "metadata_is_event_packet": False,
        "historical_live_isolation_required": True,
        "native_registry_imported": False,
        "native_replay_verified": False,
        "runnable": False,
        "source_evidence": False,
    }


V31_DUAL_CALIBRATION_ERROR = "MSC-V31-DUAL-CALIBRATION-NOT-COMPILED-334"
_V31_DUAL_CALIBRATION_LABELS = frozenset({
    "lt-rs-cal-1.1-dual-timeline", "learning_thor_rs_action_threshold_calibration_v1.1_dual_timeline.md",
    "learning_thor_rs_action_threshold_calibration_v1.1_dual_timeline", "file_00000000cf2481f5b4826b27f40db3dc",
})


def require_no_v31_dual_calibration(*labels: Any, provenance: Any = None) -> None:
    """Reject declared uncompiled dual-timeline calibration."""
    def matches(value):
        if not isinstance(value, str):
            return False
        value = value.strip().casefold().replace(chr(92), "/")
        return value.split("#", 1)[0].split("?", 1)[0].rsplit("/", 1)[-1] in _V31_DUAL_CALIBRATION_LABELS

    if any(matches(label) for label in labels):
        raise ValueError(V31_DUAL_CALIBRATION_ERROR)
    stack = [provenance]
    visited = set()
    while stack:
        item = stack.pop()
        if not isinstance(item, (dict, list, tuple)) or id(item) in visited:
            continue
        visited.add(id(item))
        if isinstance(item, (list, tuple)):
            stack.extend(item)
            continue
        if any(matches(item.get(key)) for key in (
                "calibration", "calibration_id", "calibration_ref", "calibration_version",
                "version", "semantic_schema", "source_ref", "source_path",
                "relative_path", "source_name", "source_file_id", "file_id")):
            raise ValueError(V31_DUAL_CALIBRATION_ERROR)
        stack.extend(item.get(key) for key in (
            "payload", "metadata", "provenance", "source_policy", "dependencies",
            "source_manifest", "calibration", "sources"))


def describe_v31_dual_calibration_boundary() -> dict[str, Any]:
    return {
        "calibration_id": "LT-RS-CAL-1.1-DUAL-TIMELINE",
        "source_declared_posterior_not_compiled": True,
        "chronological_replay_required": True,
        "legacy_route_masses_comparison_only": True,
        "native_posterior_compiled": False,
        "runnable": False,
        "source_evidence": False,
    }


V31_REPLAY_PREREQUISITE_ERROR = "MSC-V31-REPLAY-PREREQUISITES-UNVERIFIED-335"


def require_no_unverified_v31_replay(*, provenance: Any = None) -> None:
    """Do not accept self-declared V3.1 replay prerequisites as execution authority."""
    stack = [provenance]
    visited = set()
    while stack:
        item = stack.pop()
        if not isinstance(item, (dict, list, tuple)) or id(item) in visited:
            continue
        visited.add(id(item))
        if isinstance(item, (list, tuple)):
            stack.extend(item)
            continue
        if any(key in item for key in (
                "v31_replay_receipt", "v31_replay_prerequisites",
                "v31_replay_complete", "v31_held_out_validation",
                "v31_replay_verified")):
            raise ValueError(V31_REPLAY_PREREQUISITE_ERROR)
        stack.extend(item.get(key) for key in (
            "payload", "metadata", "provenance", "source_policy", "dependencies",
            "source_manifest", "calibration", "sources", "execution"))


def describe_v31_replay_prerequisite_boundary() -> dict[str, Any]:
    """Requirements are not proof that replay, fitting, or validation happened."""
    return {
        "historical_replay_required": True,
        "live_replay_required": True,
        "calibration_required": True,
        "transfer_weighting_required": True,
        "held_out_validation_required": True,
        "native_prerequisites_verified": False,
        "self_declared_receipt_authoritative": False,
        "runnable": False,
        "source_evidence": False,
    }


V31_HISTORICAL_TRANSFER_ERROR = "MSC-V31-HISTORICAL-TRANSFER-UNVERIFIED-336"


def require_no_unverified_v31_historical_transfer(*, provenance: Any = None) -> None:
    """Reject declared historical-transfer weights lacking native validation."""
    stack = [provenance]
    visited = set()
    while stack:
        item = stack.pop()
        if not isinstance(item, (dict, list, tuple)) or id(item) in visited:
            continue
        visited.add(id(item))
        if isinstance(item, (list, tuple)):
            stack.extend(item)
            continue
        if any(key in item for key in (
                "HistoricalTransferWeight", "historical_transfer_weight",
                "v31_historical_transfer_weight", "v31_historical_transfer_receipt")):
            raise ValueError(V31_HISTORICAL_TRANSFER_ERROR)
        stack.extend(item.get(key) for key in (
            "payload", "metadata", "provenance", "source_policy", "dependencies",
            "source_manifest", "calibration", "sources", "execution",
            "directionality_evidence"))


def describe_v31_historical_transfer_boundary() -> dict[str, Any]:
    """Record the calibration boundary without computing private transfer weights."""
    return {
        "historical_and_live_lanes_separate": True,
        "native_transfer_validation_required": True,
        "caller_declared_weight_authoritative": False,
        "native_transfer_validated": False,
        "runnable": False,
        "source_evidence": False,
    }


V31_SOURCE_GAP_ERROR = "MSC-SOURCE-GAP-NOT-EXECUTABLE-EVIDENCE-337"


def require_no_uncensored_source_gap(*, provenance: Any = None) -> None:
    """Fail closed on explicitly declared source gaps in legacy simulation inputs."""
    gap_labels = {"source_gap", "source_gap / no synthetic event / no noncontact inference"}
    stack = [provenance]
    visited = set()
    while stack:
        item = stack.pop()
        if not isinstance(item, (dict, list, tuple)) or id(item) in visited:
            continue
        visited.add(id(item))
        if isinstance(item, (list, tuple)):
            stack.extend(item)
            continue
        if item.get("source_gap") is True or any(
            isinstance(item.get(key), str) and item[key].strip().casefold() in gap_labels
            for key in ("source_status", "coverage_status", "event_status", "source_type", "status")
        ):
            raise ValueError(V31_SOURCE_GAP_ERROR)
        stack.extend(item.get(key) for key in (
            "payload", "metadata", "provenance", "source_policy", "dependencies",
            "source_manifest", "sources", "events", "packets", "execution"))


def describe_source_gap_censoring_boundary() -> dict[str, Any]:
    """Missing coverage carries no affirmative or negative observation."""
    return {
        "classification": "SOURCE_GAP",
        "censored": True,
        "synthetic_event_allowed": False,
        "nonoccurrence_inference_allowed": False,
        "source_evidence": False,
        "native_replay_implemented": False,
    }


V31_REQUIRED_RUN_COUNT = 1_000_000
V31_RUN_COUNT_ERROR = "MSC-V31-DECLARED-RUN-COUNT-NOT-AUTHORITY-338"


def require_no_unverified_v31_run_count(*, provenance: Any = None) -> None:
    """Do not confuse a declared count with a verified native execution receipt."""
    stack = [provenance]
    visited = set()
    while stack:
        item = stack.pop()
        if not isinstance(item, (dict, list, tuple)) or id(item) in visited:
            continue
        visited.add(id(item))
        if isinstance(item, (list, tuple)):
            stack.extend(item)
            continue
        for key in ("v31_required_simulation_count", "v31_simulation_count",
                    "v31_completed_run_count", "v31_run_count_receipt"):
            if key in item:
                raise ValueError(V31_RUN_COUNT_ERROR)
        stack.extend(item.get(key) for key in (
            "payload", "metadata", "provenance", "source_policy", "dependencies",
            "source_manifest", "sources", "execution"))


def describe_v31_run_count_boundary() -> dict[str, Any]:
    """Source-declared requirement, not permission or proof of execution."""
    return {
        "source_declared_required_draws": V31_REQUIRED_RUN_COUNT,
        "exact_count_required": True,
        "count_alone_authorizes_execution": False,
        "native_execution_verified": False,
        "native_completed_draws": None,
        "runnable": False,
        "source_evidence": False,
    }


V31_READINESS_ERROR = "MSC-V31-DECLARED-READINESS-NOT-EXECUTION-339"


def require_no_unverified_v31_readiness(*, provenance: Any = None) -> None:
    """Prevent source-declared readiness from authorizing legacy execution."""
    stack = [provenance]
    visited = set()
    while stack:
        item = stack.pop()
        if not isinstance(item, (dict, list, tuple)) or id(item) in visited:
            continue
        visited.add(id(item))
        if isinstance(item, (list, tuple)):
            stack.extend(item)
            continue
        if any(key in item for key in (
            "v31_ready", "v31_readiness", "v31_run_status",
            "v31_execution_status", "v31_readiness_receipt"
        )):
            raise ValueError(V31_READINESS_ERROR)
        if any(
            isinstance(item.get(key), str) and item[key].strip().casefold() in {
                "ready / not yet run",
                "ready / dual-timeline integrated / not yet run",
                "ready_for_replay_then_run",
            }
            for key in ("status", "build_status", "run_status", "execution_status")
        ):
            raise ValueError(V31_READINESS_ERROR)
        stack.extend(item.get(key) for key in (
            "payload", "metadata", "provenance", "source_policy", "dependencies",
            "source_manifest", "sources", "execution"))


def describe_v31_readiness_boundary() -> dict[str, Any]:
    """A historical source declaration is not a current runtime state."""
    return {
        "source_declared_status": "READY / NOT YET RUN",
        "source_declared_ready_for_replay": True,
        "native_replay_verified": False,
        "native_execution_verified": False,
        "native_release_verified": False,
        "native_completed_draws": None,
        "runnable": False,
        "source_evidence": False,
    }


MULTIDAY_COLOCATION_MODE_ERROR = "MSC-MULTIDAY-COLOCATION-MODE-DISABLED-340"


def require_no_multiday_colocation_mode(*, provenance: Any = None) -> None:
    """Keep the declared unsupported multi-day mode disabled."""
    labels = {"monday_to_monday", "monday_to_monday_colocation",
              "multi_day_monday_to_monday_colocation",
              "monday-to-monday", "monday-to-monday co-location"}
    stack = [provenance]
    visited = set()
    while stack:
        item = stack.pop()
        if not isinstance(item, (dict, list, tuple)) or id(item) in visited:
            continue
        visited.add(id(item))
        if isinstance(item, (list, tuple)):
            stack.extend(item)
            continue
        for key in ("monday_to_monday_enabled", "multiday_colocation_enabled",
                    "monday_to_monday_colocation_enabled"):
            if key in item and item[key] is not False:
                raise ValueError(MULTIDAY_COLOCATION_MODE_ERROR)
        if any(
            isinstance(item.get(key), str) and item[key].strip().casefold() in labels
            for key in ("mode", "simulation_mode", "scenario_mode", "scenario", "scenario_id")
        ):
            raise ValueError(MULTIDAY_COLOCATION_MODE_ERROR)
        stack.extend(item.get(key) for key in (
            "payload", "metadata", "provenance", "source_policy", "dependencies",
            "source_manifest", "sources", "execution", "nt_scenarios",
            "directionality_evidence", "configuration"))


def describe_multiday_colocation_mode_boundary() -> dict[str, Any]:
    return {
        "source_declared_enabled": False,
        "native_enabled": False,
        "native_reenable_supported": False,
        "runnable": False,
        "source_evidence": False,
    }


def evidence_seed(evidence_fingerprint: str, *, namespace: str = "MSC-V2.2") -> int:
    raw = f"{namespace}\n{str(evidence_fingerprint or '').strip()}".encode("utf-8")
    digest = hashlib.sha256(raw).digest()
    return int.from_bytes(digest[:8], "big", signed=False) & ((1 << 63) - 1)


def _piecewise_quantile(prior: dict[str, Any], u: float) -> float:
    low = float(prior["low"])
    central = float(prior["central"])
    high = float(prior["high"])
    if not (0.0 <= low <= central <= high <= 1.0):
        raise ValueError("lattice prior must satisfy 0 <= low <= central <= high <= 1")
    if u <= 0.5:
        return low + (central - low) * (u / 0.5)
    return central + (high - central) * ((u - 0.5) / 0.5)


def _validate_lattice(priors: list[dict[str, Any]], prefix: str) -> list[dict[str, Any]]:
    if not isinstance(priors, list) or len(priors) != 10:
        raise ValueError(f"{prefix} lattice must contain exactly 10 rung priors")
    normalized = []
    for index, item in enumerate(priors, start=1):
        if not isinstance(item, dict):
            raise ValueError(f"{prefix}{index} prior must be an object")
        row = dict(item)
        row["level"] = str(row.get("level") or f"{prefix}{index}")
        if row["level"] != f"{prefix}{index}":
            raise ValueError(f"{prefix} lattice must be ordered {prefix}1..{prefix}10")
        _piecewise_quantile(row, 0.5)
        normalized.append(row)
    for key in ("low", "central", "high"):
        values = [float(item[key]) for item in normalized]
        if values != sorted(values):
            raise ValueError(f"{prefix} lattice {key} values must be monotonic")
    return normalized


def _validate_triangular(value: list[float] | tuple[float, float, float], name: str) -> tuple[float, float, float]:
    if not isinstance(value, (list, tuple)) or len(value) != 3:
        raise ValueError(f"{name} must be [low,mode,high]")
    low, mode, high = (float(value[0]), float(value[1]), float(value[2]))
    if not 0.0 <= low <= mode <= high <= 1.0:
        raise ValueError(f"{name} must satisfy 0 <= low <= mode <= high <= 1")
    return low, mode, high


def _categorical(rng: random.Random, weights: dict[str, float]) -> str:
    cleaned = [(str(k), max(0.0, float(v))) for k, v in weights.items()]
    total = sum(value for _, value in cleaned)
    if total <= 0:
        raise ValueError("categorical weights must have positive mass")
    x = rng.random() * total
    acc = 0.0
    for key, value in cleaned:
        acc += value
        if x <= acc:
            return key
    return cleaned[-1][0]


def _posterior(alpha: dict[str, float]) -> dict[str, dict[str, float]]:
    values = {str(key): float(value) for key, value in alpha.items()}
    if not values or any(value <= 0 for value in values.values()):
        raise ValueError("Dirichlet alpha values must all be positive")
    total = sum(values.values())
    z90 = 1.6448536269514722
    output = {}
    for key, value in values.items():
        mean = value / total
        variance = value * (total - value) / (total * total * (total + 1.0))
        sd = math.sqrt(max(0.0, variance))
        output[key] = {
            "alpha": value,
            "posterior_mean": mean,
            "approx_90_interval_low": max(0.0, mean - z90 * sd),
            "approx_90_interval_high": min(1.0, mean + z90 * sd),
        }
    return output


def _beta_summary(pair: list[float] | tuple[float, float]) -> dict[str, float]:
    if not isinstance(pair, (list, tuple)) or len(pair) != 2:
        raise ValueError("beta prior must contain [alpha,beta]")
    a, b = float(pair[0]), float(pair[1])
    if a <= 0 or b <= 0:
        raise ValueError("beta parameters must be positive")
    total = a + b
    mean = a / total
    variance = a * b / (total * total * (total + 1.0))
    sd = math.sqrt(max(0.0, variance))
    z90 = 1.6448536269514722
    return {
        "alpha": a,
        "beta": b,
        "posterior_mean": mean,
        "approx_90_interval_low": max(0.0, mean - z90 * sd),
        "approx_90_interval_high": min(1.0, mean + z90 * sd),
    }


def _highest_level(score: float, thresholds: list[float]) -> int:
    level = 0
    for index, threshold in enumerate(thresholds, start=1):
        if score >= threshold:
            level = index
        else:
            break
    return level


def _distribution_table(exact_counts: list[int], prefix: str, total: int) -> list[dict[str, Any]]:
    cumulative = [0] * len(exact_counts)
    running = 0
    for index in range(len(exact_counts) - 1, -1, -1):
        running += exact_counts[index]
        cumulative[index] = running
    return [
        {
            "level": f"{prefix}{index}",
            "exact_highest_count": int(exact_counts[index]),
            "exact_highest_frequency": exact_counts[index] / total,
            "reached_at_least_count": int(cumulative[index]),
            "reached_at_least_frequency": cumulative[index] / total,
        }
        for index in range(len(exact_counts))
    ]


def _hist_quantile(hist: list[int], q: float, total: int) -> float:
    if total <= 0:
        return 0.0
    target = max(1, int(math.ceil(q * total)))
    running = 0
    bins = len(hist)
    for index, count in enumerate(hist):
        running += count
        if running >= target:
            return (index + 0.5) / bins
    return 1.0


def _lattice_summary(priors: list[dict[str, Any]], sums: list[float], total: int) -> list[dict[str, Any]]:
    rows = []
    for index, item in enumerate(priors):
        rows.append(
            {
                "level": item["level"],
                "mean": sums[index] / total,
                "p05": _piecewise_quantile(item, 0.05),
                "median": _piecewise_quantile(item, 0.5),
                "p95": _piecewise_quantile(item, 0.95),
                "prior": {
                    "low": float(item["low"]),
                    "central": float(item["central"]),
                    "high": float(item["high"]),
                },
                "evidence_status": item.get("evidence_status"),
                "confidence": item.get("confidence"),
                "semantic": item.get("semantic"),
            }
        )
    return rows


def _gap_summary(priors: list[dict[str, Any]], sums: list[float], total: int) -> list[dict[str, Any]]:
    result = []
    for index in range(len(priors) - 1):
        left, right = priors[index], priors[index + 1]
        result.append(
            {
                "gap": f"{left['level']}→{right['level']}",
                "mean": (sums[index + 1] - sums[index]) / total,
                "p05": _piecewise_quantile(right, 0.05) - _piecewise_quantile(left, 0.05),
                "median": _piecewise_quantile(right, 0.5) - _piecewise_quantile(left, 0.5),
                "p95": _piecewise_quantile(right, 0.95) - _piecewise_quantile(left, 0.95),
            }
        )
    return result


def _gate_state_value(gate_state: dict[str, Any], key: str) -> str:
    raw = gate_state.get(key)
    if isinstance(raw, dict):
        return str(raw.get("state") or "unknown").lower()
    return str(raw or "unknown").lower()


def _validate_nt_scenarios(items: list[dict[str, Any]] | None) -> list[dict[str, Any]]:
    if items is None:
        return []
    if not isinstance(items, list):
        raise ValueError("nt_scenarios must be a list")
    by_level: dict[str, dict[str, Any]] = {}
    for item in items:
        if not isinstance(item, dict):
            raise ValueError("NT scenario must be an object")
        level = str(item.get("level") or "").upper()
        if level not in NT_LEVELS:
            raise ValueError("NT scenario level must be NT0..NT7")
        row = dict(item)
        row["level"] = level
        for key in ("required_r_level", "required_s_level"):
            if row.get(key) is not None:
                value = int(row[key])
                if not 0 <= value <= 10:
                    raise ValueError(f"{key} must be 0..10")
                row[key] = value
        gates = row.get("gate_keys") or []
        if not isinstance(gates, list):
            raise ValueError("gate_keys must be a list")
        row["gate_keys"] = [str(value) for value in gates]
        by_level[level] = row
    return [by_level[level] for level in NT_LEVELS if level in by_level]


def run_full_simulation(
    *,
    evidence_fingerprint: str,
    s_lattice: list[dict[str, Any]],
    r_lattice: list[dict[str, Any]],
    s_output_triangular: list[float] | tuple[float, float, float],
    r_output_triangular: list[float] | tuple[float, float, float],
    initiator_alpha: dict[str, float],
    driver_alpha: dict[str, float],
    primary_initiator: str,
    mechanics_beta: dict[str, list[float] | tuple[float, float]],
    historical_frontiers: dict[str, Any],
    current_frontiers: dict[str, Any],
    gate_state: dict[str, Any],
    directionality_evidence: dict[str, Any] | None = None,
    nt_scenarios: list[dict[str, Any]] | None = None,
    simulation_count: int = SIMULATION_COUNT_REQUIRED,
    test_mode: bool = False,
    protocol_id: str | None = None,
    simulator_build: str | None = None,
) -> dict[str, Any]:
    require_no_legacy_v3_protocol(protocol_id, provenance=directionality_evidence)
    require_no_v31_protocol(protocol_id, provenance=directionality_evidence)
    require_no_legacy_v3_build(simulator_build, provenance=directionality_evidence)
    require_no_v31_build(simulator_build, provenance=directionality_evidence)
    require_no_v31_replay_integration(provenance=directionality_evidence)
    require_no_v31_event_registry(provenance=directionality_evidence)
    require_no_v31_dual_calibration(provenance=directionality_evidence)
    require_no_unverified_v31_replay(provenance=directionality_evidence)
    require_no_unverified_v31_historical_transfer(provenance=directionality_evidence)
    require_no_uncensored_source_gap(provenance=directionality_evidence)
    require_no_unverified_v31_run_count(provenance=directionality_evidence)
    require_no_unverified_v31_readiness(provenance=directionality_evidence)
    require_no_multiday_colocation_mode(provenance=[directionality_evidence, nt_scenarios])
    if simulation_count <= 0:
        raise ValueError("simulation_count must be positive")
    if not test_mode and simulation_count != SIMULATION_COUNT_REQUIRED:
        raise ValueError(
            f"production full run requires exactly {SIMULATION_COUNT_REQUIRED} draws"
        )

    s_priors = _validate_lattice(s_lattice, "S")
    r_priors = _validate_lattice(r_lattice, "R")
    s_tri = _validate_triangular(s_output_triangular, "s_output_triangular")
    r_tri = _validate_triangular(r_output_triangular, "r_output_triangular")
    initiator_stats = _posterior(initiator_alpha)
    driver_stats = _posterior(driver_alpha)
    initiator_weights = {key: value["posterior_mean"] for key, value in initiator_stats.items()}
    driver_weights = {key: value["posterior_mean"] for key, value in driver_stats.items()}
    if primary_initiator not in initiator_weights:
        raise ValueError("primary_initiator must exist in initiator_alpha")
    if set(mechanics_beta) != REQUIRED_MECHANICS:
        missing = sorted(REQUIRED_MECHANICS - set(mechanics_beta))
        extra = sorted(set(mechanics_beta) - REQUIRED_MECHANICS)
        raise ValueError(f"mechanics_beta keys mismatch; missing={missing}, extra={extra}")
    mechanic_stats = {key: _beta_summary(value) for key, value in mechanics_beta.items()}
    mechanic_means = {key: value["posterior_mean"] for key, value in mechanic_stats.items()}
    scenarios = _validate_nt_scenarios(nt_scenarios)
    evidence_meta = dict(directionality_evidence or {})

    release_requirements_missing = []
    if len(scenarios) != 8:
        release_requirements_missing.append("complete_nt0_nt7_scenario_axis")
    for key in ("raw_current_episode_counts", "smoothing_prior", "evidence_status"):
        if key not in evidence_meta:
            release_requirements_missing.append(f"directionality_evidence.{key}")
    # The unverified transfer field is prohibited, not a release prerequisite.
    # Native historical transfer validation has no authoritative implementation yet.
    if not test_mode:
        release_requirements_missing.append("native_historical_transfer_validation")
    if not historical_frontiers:
        release_requirements_missing.append("historical_frontiers")
    if not current_frontiers:
        release_requirements_missing.append("current_frontiers")

    seed = evidence_seed(evidence_fingerprint)
    rng = random.Random(seed)
    s_sums = [0.0] * 10
    r_sums = [0.0] * 10
    monotonic_draws = 0
    initiator_counts = {key: 0 for key in initiator_weights}
    driver_counts = {key: 0 for key in driver_weights}
    mechanic_counts = {key: 0 for key in mechanic_means}
    primary_draws = 0
    s_exact = [0] * 11
    r_exact = [0] * 11
    s_cross = {key: [0] * 11 for key in initiator_weights}
    r_cross = {key: [0] * 11 for key in initiator_weights}
    scenario_counts = {
        row["level"]: {"capacity_meets_model_load": 0}
        for row in scenarios
    }

    hist_bins = 2000
    u_hist = [0] * hist_bins
    checkpoint_target = min(100_000, max(100, simulation_count // 10))
    checkpoint_hist = None
    checkpoint_count = 0

    for draw_index in range(1, simulation_count + 1):
        u = rng.random()
        u_hist[min(hist_bins - 1, int(u * hist_bins))] += 1
        if draw_index == checkpoint_target:
            checkpoint_hist = list(u_hist)
            checkpoint_count = draw_index

        s_thresholds = [_piecewise_quantile(item, u) for item in s_priors]
        r_thresholds = [_piecewise_quantile(item, u) for item in r_priors]
        if all(s_thresholds[i] <= s_thresholds[i + 1] for i in range(9)) and all(
            r_thresholds[i] <= r_thresholds[i + 1] for i in range(9)
        ):
            monotonic_draws += 1
        for index, value in enumerate(s_thresholds):
            s_sums[index] += value
        for index, value in enumerate(r_thresholds):
            r_sums[index] += value

        initiator = _categorical(rng, initiator_weights)
        driver = _categorical(rng, driver_weights)
        initiator_counts[initiator] += 1
        driver_counts[driver] += 1
        if initiator == primary_initiator:
            primary_draws += 1
            for key, probability in mechanic_means.items():
                if rng.random() < probability:
                    mechanic_counts[key] += 1

        s_score = rng.triangular(s_tri[0], s_tri[2], s_tri[1])
        r_score = rng.triangular(r_tri[0], r_tri[2], r_tri[1])
        s_level = _highest_level(s_score, s_thresholds)
        r_level = _highest_level(r_score, r_thresholds)
        s_exact[s_level] += 1
        r_exact[r_level] += 1
        s_cross[initiator][s_level] += 1
        r_cross[initiator][r_level] += 1

        for scenario in scenarios:
            required_s = int(scenario.get("required_s_level") or 0)
            required_r = int(scenario.get("required_r_level") or 0)
            if s_level >= required_s and r_level >= required_r:
                scenario_counts[scenario["level"]]["capacity_meets_model_load"] += 1

    if checkpoint_hist is None:
        checkpoint_hist = list(u_hist)
        checkpoint_count = simulation_count

    convergence_rows = []
    max_abs_difference = 0.0
    for domain, priors in (("S", s_priors), ("R", r_priors)):
        for quantile in (0.05, 0.5, 0.95):
            checkpoint_u = _hist_quantile(checkpoint_hist, quantile, checkpoint_count)
            full_u = _hist_quantile(u_hist, quantile, simulation_count)
            for prior in priors:
                early = _piecewise_quantile(prior, checkpoint_u)
                full = _piecewise_quantile(prior, full_u)
                difference = abs(early - full)
                max_abs_difference = max(max_abs_difference, difference)
                convergence_rows.append(
                    {
                        "domain": domain,
                        "level": prior["level"],
                        "quantile": quantile,
                        "checkpoint": early,
                        "full": full,
                        "abs_difference": difference,
                    }
                )

    nt_results = []
    for scenario in scenarios:
        gates = {
            key: _gate_state_value(gate_state, key)
            for key in scenario["gate_keys"]
        }
        blocked = any(value in {"closed", "blocked"} for value in gates.values())
        count = scenario_counts[scenario["level"]]["capacity_meets_model_load"]
        nt_results.append(
            {
                "level": scenario["level"],
                "scenario_class": scenario.get("scenario_class"),
                "primary_loading": scenario.get("primary_loading"),
                "required_r_level": scenario.get("required_r_level"),
                "required_s_level": scenario.get("required_s_level"),
                "gate_states": gates,
                "gate_blocked": blocked,
                "source_evidence_classification": scenario.get("evidence_classification", "UNKNOWN"),
                "model_capacity_meets_load_count": count,
                "model_capacity_meets_load_frequency": count / simulation_count,
                "classification_changed_by_uncertainty_draws": False,
                "effective_gate_result": "BLOCKED" if blocked else "NOT_BLOCKED_BY_CONFIGURED_GATE",
            }
        )

    release_valid = (
        not test_mode
        and simulation_count == SIMULATION_COUNT_REQUIRED
        and monotonic_draws == simulation_count
        and not release_requirements_missing
    )
    return {
        "schema": SCHEMA,
        "release_valid": release_valid,
        "test_mode": bool(test_mode),
        "release_requirements_missing": release_requirements_missing,
        "simulation_count_required": SIMULATION_COUNT_REQUIRED,
        "simulation_count_actual": simulation_count,
        "sampler": THRESHOLD_SAMPLER,
        "seed_policy": SEED_POLICY,
        "seed": seed,
        "evidence_fingerprint_sha256": hashlib.sha256(
            str(evidence_fingerprint or "").encode("utf-8")
        ).hexdigest(),
        "output_envelopes": {
            "s_triangular": list(s_tri),
            "r_triangular": list(r_tri),
            "historical_frontiers_injected_into_current_capacity": False,
        },
        "threshold_lattice": {
            "s": _lattice_summary(s_priors, s_sums, simulation_count),
            "r": _lattice_summary(r_priors, r_sums, simulation_count),
            "s_adjacent_gaps": _gap_summary(s_priors, s_sums, simulation_count),
            "r_adjacent_gaps": _gap_summary(r_priors, r_sums, simulation_count),
            "monotonic_draws": monotonic_draws,
            "monotonicity_pass": monotonic_draws == simulation_count,
            "shared_percentile_per_draw": True,
        },
        "convergence": {
            "method": "shared-rank histogram checkpoint vs full-run threshold quantiles",
            "checkpoint_draws": checkpoint_count,
            "histogram_bins": hist_bins,
            "max_absolute_threshold_quantile_difference": max_abs_difference,
            "details": convergence_rows,
        },
        "directionality": {
            "initiator": {
                key: {
                    **initiator_stats[key],
                    "count": initiator_counts[key],
                    "model_frequency": initiator_counts[key] / simulation_count,
                }
                for key in initiator_counts
            },
            "driver": {
                key: {
                    **driver_stats[key],
                    "count": driver_counts[key],
                    "model_frequency": driver_counts[key] / simulation_count,
                }
                for key in driver_counts
            },
            "evidence_basis": evidence_meta,
            "sampled_separately": True,
        },
        "primary_initiator_mechanics": {
            "initiator": primary_initiator,
            "draws": primary_draws,
            "metrics": {
                key: {
                    **mechanic_stats[key],
                    "count": mechanic_counts[key],
                    "conditional_model_frequency": (
                        mechanic_counts[key] / primary_draws if primary_draws else 0.0
                    ),
                    "evidence_status": (
                        evidence_meta.get("mechanics_evidence_status") or {}
                    ).get(key),
                }
                for key in mechanic_counts
            },
        },
        "rung_achievement": {
            "s": _distribution_table(s_exact, "S", simulation_count),
            "r": _distribution_table(r_exact, "R", simulation_count),
            "historical_frontiers": historical_frontiers,
            "current_frontiers": current_frontiers,
            "initiator_cross_tab": {
                "label": "GLOBAL-DIRECTIONALITY × LEVEL-ACHIEVEMENT / NOT RUNG-CONDITIONED",
                "s": {key: _distribution_table(counts, "S", simulation_count) for key, counts in s_cross.items()},
                "r": {key: _distribution_table(counts, "R", simulation_count) for key, counts in r_cross.items()},
            },
        },
        "naughty_test": {
            "mode": "INDEPENDENT_COUNTERFACTUAL",
            "sequential_history_claim": False,
            "scenarios": nt_results,
            "higher_level_implies_progression": False,
            "nt_level_is_consent_frontier": False,
            "nt_level_is_predicted_willingness": False,
        },
        "gate_state": gate_state,
        "assertions": {
            "simulation_frequency_is_behavior_probability": False,
            "simulation_frequency_is_consent_probability": False,
            "simulation_frequency_is_hidden_desire_probability": False,
            "source_evidence_mutated": False,
            "gate_state_mutated": False,
            "formal_wall_mutated": False,
            "historical_frontier_mutated": False,
            "current_frontier_mutated": False,
            "gate_evidence_overrides_model": True,
            "consent_frontier_independent": True,
            "observable_selectable_selected_enacted_distinct": True,
            "action_frontier_equals_consent_frontier": False,
        },
        "interpretation": (
            "Frequencies quantify robustness/uncertainty under the configured model only; "
            "they are not forecasts of another person's choices."
        ),
    }
