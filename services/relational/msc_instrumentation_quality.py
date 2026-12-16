"""Read-only instrumentation-quality contracts.

These generic diagnostics accept explicit equipment/software measurement
metadata only. They do not collect events, score people, or infer hidden
behavior, intent, selection, or consent.
"""
from __future__ import annotations

from typing import Any


def describe_measurement_coverage(*, calibration_available: bool | None = None,
                                  coverage_complete: bool | None = None) -> dict[str, Any]:
    """Report measurement availability without inferring traffic or its absence."""
    for value in (calibration_available, coverage_complete):
        if value is not None and not isinstance(value, bool):
            raise ValueError("coverage metadata must be boolean or unknown")
    if calibration_available is False:
        status = "NO_CALIBRATED_MEASUREMENT"
    elif calibration_available is True and coverage_complete is True:
        status = "CALIBRATED_COVERAGE_DECLARED"
    elif coverage_complete is False:
        status = "INCOMPLETE_COVERAGE"
    else:
        status = "UNKNOWN_NO_DATA"
    return {
        "measurement_status": status,
        "calibration_available": calibration_available,
        "coverage_complete": coverage_complete,
        "traffic_status": "UNKNOWN_NO_DATA",
        "traffic_absence_inferred": False,
        "traffic_presence_inferred": False,
        "historical_measurement_backfilled": False,
        "source_evidence": False,
        "state_mutation": False,
    }


def describe_sensor_deployment_lag(*, reference_depth: int | None = None,
                                   instrumented_depth: int | None = None,
                                   same_horizon_verified: bool = False,
                                   comparable_scale_verified: bool = False) -> dict[str, Any]:
    """Qualitative coverage lag for explicitly supplied equipment/software metadata.

    No actual depth is inferred, no numeric lag is estimated, and later
    measurements never backfill earlier horizons. Caller declarations do
    not constitute independent verification or evidence.
    """
    for depth in (reference_depth, instrumented_depth):
        if depth is not None and (type(depth) is not int or depth < 0):
            raise ValueError("declared depth must be a nonnegative integer or unknown")
    for flag in (same_horizon_verified, comparable_scale_verified):
        if type(flag) is not bool:
            raise ValueError("comparison declarations must be boolean")
    status = "UNKNOWN_NO_DATA"
    if reference_depth is not None and instrumented_depth is not None:
        if same_horizon_verified and comparable_scale_verified:
            if reference_depth > instrumented_depth:
                status = "DECLARED_COVERAGE_LAG"
            elif reference_depth == instrumented_depth:
                status = "DECLARED_DEPTHS_EQUAL"
            else:
                status = "UNRESOLVED_DEPTH_ORDER"
        else:
            status = "UNVERIFIED_COMPARABILITY"
    return {
        "deployment_lag_status": status,
        "reference_depth_inferred": False,
        "numeric_lag_estimated": False,
        "historical_measurement_backfilled": False,
        "independent_verification": False,
        "source_evidence": False,
        "state_mutation": False,
    }



def describe_sensor_test_coverage(*, prior_trace_only: bool | None = None,
                                  repeated_material_test_signal: bool | None = None,
                                  adequate_test_coverage: bool | None = None) -> dict[str, Any]:
    """Classify explicit non-personal equipment/software test declarations.

    A candidate is not a calibrated measurement, installed occupancy,
    authorization or deployment. No event collection or threshold fitting.
    """
    declarations = (prior_trace_only, repeated_material_test_signal, adequate_test_coverage)
    if any(value is not None and type(value) is not bool for value in declarations):
        raise ValueError("test declarations must be boolean or unknown")
    if any(value is False for value in declarations):
        status = "CANDIDATE_BLOCKED"
    elif any(value is None for value in declarations):
        status = "UNKNOWN_NO_DATA"
    else:
        status = "DECLARED_SENSOR_TEST_CANDIDATE"
    return {
        "sensor_test_status": status,
        "calibration_inferred": False,
        "occupancy_inferred": False,
        "authorization_inferred": False,
        "deployment_inferred": False,
        "independent_verification": False,
        "source_evidence": False,
        "state_mutation": False,
    }



_TEST_STAGES = ("TRACE", "VAPOR_DENSE", "SENSOR_WETTED", "CALIBRATABLE")


def review_sensor_test_stage(*, current_stage: str | None = None,
                             requested_stage: str | None = None,
                             stage_review_accepted: bool | None = None) -> dict[str, Any]:
    """Review an explicit equipment/software test-stage request without applying it.

    This diagnostic is not an interpersonal model or authorization mechanism.
    Selection and enactment are outside its authority.
    """
    if stage_review_accepted is not None and type(stage_review_accepted) is not bool:
        raise ValueError("stage review declaration must be boolean or unknown")
    for stage in (current_stage, requested_stage):
        if stage is not None and (type(stage) is not str or
                stage not in (*_TEST_STAGES, "SELECTED", "ENACTED")):
            raise ValueError("unrecognized test stage")
    candidate = None
    if current_stage in ("SELECTED", "ENACTED") or requested_stage in ("SELECTED", "ENACTED"):
        status = "OUTSIDE_DIAGNOSTIC_AUTHORITY"
    elif current_stage is None or requested_stage is None:
        status = "UNKNOWN_NO_DATA"
    elif current_stage == requested_stage:
        status = "NO_CHANGE_REQUESTED"
    elif _TEST_STAGES.index(requested_stage) != _TEST_STAGES.index(current_stage) + 1:
        status = "NONADJACENT_OR_REVERSE_BLOCKED"
    elif stage_review_accepted is not True:
        status = "REVIEW_NOT_ACCEPTED" if stage_review_accepted is False else "UNKNOWN_NO_DATA"
    else:
        status = "DECLARED_ADJACENT_CANDIDATE"
        candidate = requested_stage
    return {
        "transition_status": status,
        "current_stage": current_stage,
        "candidate_stage": candidate,
        "automatic_progression": False,
        "authorization_inferred": False,
        "deployment_inferred": False,
        "independent_verification": False,
        "source_evidence": False,
        "state_mutation": False,
    }



def describe_sensor_test_noninference(*, declared_stage: str | None = None) -> dict[str, Any]:
    """Keep equipment/software test metadata separate from installation status.

    No diagnostic declaration establishes occupancy, authorization, deployment,
    or consent. This function accepts no personal or event-level data.
    """
    if declared_stage is not None and (type(declared_stage) is not str or
            declared_stage not in (*_TEST_STAGES, "SELECTED", "ENACTED")):
        raise ValueError("unrecognized test stage")
    if declared_stage is None:
        status = "UNKNOWN_NO_DATA"
    elif declared_stage in ("SELECTED", "ENACTED"):
        status = "OUTSIDE_DIAGNOSTIC_AUTHORITY"
    else:
        status = "DIAGNOSTIC_DECLARATION_ONLY"
    return {
        "boundary_status": status,
        "occupancy_status": "UNKNOWN_NO_DATA",
        "authorization_status": "UNKNOWN_NO_DATA",
        "deployment_status": "UNKNOWN_NO_DATA",
        "occupancy_inferred": False,
        "authorization_inferred": False,
        "deployment_inferred": False,
        "consent_inferred": False,
        "independent_verification": False,
        "source_evidence": False,
        "state_mutation": False,
    }



def describe_observation_cap(*, resolution_available: bool | None = None) -> dict[str, Any]:
    """Describe an explicit equipment/software measurement limitation only.

    Neither a resolved nor an unresolved instrument establishes route or
    traffic state, gate state, or permission.
    """
    if resolution_available is not None and type(resolution_available) is not bool:
        raise ValueError("resolution declaration must be boolean or unknown")
    if resolution_available is None:
        status = "UNKNOWN_NO_DATA"
    elif resolution_available is False:
        status = "DECLARED_OBSERVATION_LIMIT"
    else:
        status = "DECLARED_RESOLUTION_AVAILABLE"
    return {
        "observation_status": status,
        "traffic_status": "UNKNOWN_NO_DATA",
        "route_status": "UNKNOWN_NO_DATA",
        "gate_status": "UNKNOWN_NO_DATA",
        "traffic_inferred": False,
        "gate_state_inferred": False,
        "permission_granted": False,
        "independent_verification": False,
        "source_evidence": False,
        "state_mutation": False,
    }



def describe_measurement_change(*, comparable_test_conditions: bool | None = None,
                                review_accepted: bool | None = None,
                                improvement_declared: bool | None = None) -> dict[str, Any]:
    """Describe a reviewed equipment/software test change, not a boundary change.

    Caller declarations do not independently establish verification.
    No personal signals, pressure, or willingness are assessed.
    """
    for value in (comparable_test_conditions, review_accepted, improvement_declared):
        if value is not None and type(value) is not bool:
            raise ValueError("test declarations must be boolean or unknown")
    if comparable_test_conditions is False:
        status = "INCOMPARABLE_TEST_CONDITIONS"
    elif review_accepted is False:
        status = "REVIEW_NOT_ACCEPTED"
    elif any(value is None for value in
             (comparable_test_conditions, review_accepted, improvement_declared)):
        status = "UNKNOWN_NO_DATA"
    elif improvement_declared:
        status = "DECLARED_MEASUREMENT_IMPROVEMENT"
    else:
        status = "DECLARED_NO_MEASUREMENT_IMPROVEMENT"
    return {
        "measurement_change_status": status,
        "gate_status": "UNKNOWN_NO_DATA",
        "gate_transition_authorized": False,
        "gate_reopened": False,
        "consent_inferred": False,
        "permission_granted": False,
        "independent_verification": False,
        "source_evidence": False,
        "state_mutation": False,
    }
