"""Read-only engineering test and first-person reflection declarations.

No personal event ingestion, relationship scoring, inferred intent or consent.
"""
from __future__ import annotations

from typing import Any


def _flags(values: dict[str, bool | None]) -> dict[str, str]:
    for value in values.values():
        if value is not None and type(value) is not bool:
            raise ValueError("test declarations must be boolean or unknown")
    return {key: "UNKNOWN_NO_DATA" if value is None else
            "DECLARED_PRESENT" if value else "DECLARED_ABSENT"
            for key, value in values.items()}


def _no_authority() -> dict[str, bool]:
    return {
        "independent_verification": False,
        "personal_state_inferred": False,
        "consent_inferred": False,
        "permission_granted": False,
        "source_evidence": False,
        "state_mutation": False,
    }


def describe_test_effects(*, fresh_input: bool | None = None,
                          live_flow: bool | None = None,
                          deposition: bool | None = None,
                          vapor_generation: bool | None = None,
                          constraint_telemetry: bool | None = None,
                          sensor_test_coverage: bool | None = None) -> dict[str, Any]:
    """Keep explicit effects of a non-personal engineering test independent."""
    effects = _flags({
        "fresh_input": fresh_input, "live_flow": live_flow,
        "deposition": deposition, "vapor_generation": vapor_generation,
        "constraint_telemetry": constraint_telemetry,
        "sensor_test_coverage": sensor_test_coverage,
    })
    return {"effects": effects, "effects_inferred": False, **_no_authority()}


def describe_structural_inspection(*, foundation_defect: bool | None = None,
                                   wiring_defect: bool | None = None,
                                   routing_defect: bool | None = None,
                                   access_control_defect: bool | None = None,
                                   safety_defect: bool | None = None) -> dict[str, Any]:
    """Classify equipment/software inspection declarations, not people."""
    findings = _flags({
        "foundation_defect": foundation_defect,
        "wiring_defect": wiring_defect,
        "routing_defect": routing_defect,
        "access_control_defect": access_control_defect,
        "safety_defect": safety_defect,
    })
    if "DECLARED_PRESENT" in findings.values():
        status = "DECLARED_STRUCTURAL_DEFECT"
    elif "UNKNOWN_NO_DATA" in findings.values():
        status = "UNKNOWN_NO_DATA"
    else:
        status = "NO_DEFECT_REPORTED_NOT_CLEARANCE"
    return {
        "inspection_class": "STRUCTURAL_INSPECTION",
        "inspection_status": status,
        "findings": findings,
        "operator_readiness_inferred": False,
        "structural_safety_verified": False,
        **_no_authority(),
    }


def describe_self_reflection(*, follow_through_support_requested: bool | None = None,
                              planning_support_requested: bool | None = None,
                              maintenance_support_requested: bool | None = None,
                              self_regulation_support_requested: bool | None = None) -> dict[str, Any]:
    """Record only one's own explicit support requests, not readiness judgments.

    No assessment of another person's feedback, motives or role is performed.
    """
    requests = _flags({
        "follow_through_support_requested": follow_through_support_requested,
        "planning_support_requested": planning_support_requested,
        "maintenance_support_requested": maintenance_support_requested,
        "self_regulation_support_requested": self_regulation_support_requested,
    })
    return {
        "inspection_class": "FIRST_PERSON_REFLECTION",
        "support_requests": requests,
        "readiness_status": "UNKNOWN_NO_DATA",
        "readiness_score": None,
        "inspector_role_inferred": False,
        "structural_state_inferred": False,
        **_no_authority(),
    }


def describe_task_execution_gap(*, plan_declared: bool | None = None,
                                 completion_declared: bool | None = None,
                                 matching_task_scope_declared: bool | None = None) -> dict[str, Any]:
    """Compare declarations for the same non-personal software/equipment task.

    No independent verification, personal reliability judgment or
    authorization follows from a task completion declaration.
    """
    declarations = _flags({
        "plan": plan_declared,
        "completion": completion_declared,
        "matching_scope": matching_task_scope_declared,
    })
    if matching_task_scope_declared is False:
        status = "INCOMPARABLE_TASK_SCOPE"
    elif any(value is None for value in
             (plan_declared, completion_declared, matching_task_scope_declared)):
        status = "UNKNOWN_NO_DATA"
    elif not plan_declared:
        status = "NO_PLAN_DECLARED_NO_COMPARISON"
    elif completion_declared:
        status = "DECLARED_PLAN_AND_COMPLETION"
    else:
        status = "DECLARED_EXECUTION_GAP"
    return {
        "execution_status": status,
        "declarations": declarations,
        "completion_verified": False,
        "reliability_score": None,
        "relational_modifier_computed": False,
        **_no_authority(),
    }


def describe_network_concepts(*, backbone_healthy: bool | None = None,
                              service_available: bool | None = None,
                              traffic_observed: bool | None = None,
                              authorization_declared: bool | None = None,
                              deployment_declared: bool | None = None,
                              telemetry_available: bool | None = None,
                              fault_alarm_reported: bool | None = None,
                              operational_reliability_declared: bool | None = None,
                              capacity_sufficient_declared: bool | None = None) -> dict[str, Any]:
    """Separate explicit non-personal infrastructure declarations.

    A declaration about traffic, telemetry or deployment cannot verify
    authorization, nor does authorization establish deployment. Operational
    reliability refers to equipment/software, not an assessment of people.
    """
    concepts = _flags({
        "backbone_health": backbone_healthy,
        "service_availability": service_available,
        "service_traffic": traffic_observed,
        "authorization": authorization_declared,
        "deployment": deployment_declared,
        "telemetry": telemetry_available,
        "fault_alarms": fault_alarm_reported,
        "operational_reliability": operational_reliability_declared,
        "capacity_sufficient": capacity_sufficient_declared,
    })
    return {
        "model": "DCM",
        "concepts": concepts,
        "cross_field_inference": False,
        "authorization_verified": False,
        "deployment_verified": False,
        **_no_authority(),
    }


def describe_packet_delivery(*, delivery_declared: bool | None = None,
                             endpoint_response_declared: bool | None = None,
                             authorization_declared: bool | None = None,
                             enactment_declared: bool | None = None) -> dict[str, Any]:
    """Preserve independent declarations about a non-personal network packet."""
    declarations = _flags({
        "delivery": delivery_declared,
        "endpoint_response": endpoint_response_declared,
        "authorization": authorization_declared,
        "enactment": enactment_declared,
    })
    return {
        "declarations": declarations,
        "delivery_implies_authorization": False,
        "authorization_implies_enactment": False,
        "authorization_verified": False,
        "enactment_verified": False,
        **_no_authority(),
    }


def describe_temporal_feasibility(*, topology_possible: bool | None = None,
                                  time_horizon_fits: bool | None = None,
                                  available_now: bool | None = None) -> dict[str, Any]:
    """Compare explicit non-personal planning declarations without forecasting."""
    declarations = _flags({
        "topology_possible": topology_possible,
        "time_horizon_fits": time_horizon_fits,
        "available_now": available_now,
    })
    if topology_possible is False:
        status = "DECLARED_TOPOLOGY_CONSTRAINT"
    elif topology_possible is None:
        status = "UNKNOWN_NO_DATA"
    elif time_horizon_fits is False:
        status = "DECLARED_TIME_HORIZON_CONSTRAINT"
    elif time_horizon_fits is None:
        status = "UNKNOWN_NO_DATA"
    else:
        status = "DECLARED_HORIZON_FIT_NOT_CLEARANCE"
    return {
        "declarations": declarations,
        "timing_status": status,
        "route_verified": False,
        "availability_inferred": False,
        "forecast_computed": False,
        **_no_authority(),
    }


# Conceptual engineering labels only; no numerical or personal state conversion.
_ENGINEERING_CROSSWALK = {
    "durable_baseline": ("installed floor", "settled sediment", "foundation", "persistent infrastructure"),
    "current_state": ("current floor condition", "live liquid level", "current room use", "active service state"),
    "weak_signal": ("candidate material density", "vapor", "distant inspection signal", "telemetry/logs"),
    "uncalibrated_traffic": ("settlement pressure", "dense vapor", "repeated inspection returns", "diagnostic traffic"),
    "measurable_band": ("floor candidate", "sensor wetting", "inspectable system", "calibratable service telemetry"),
    "modifier": ("resistance to shift", "leak/resistance", "defect/load constraint", "latency/capacity/risk"),
    "gate": ("promotion constraint", "valve/cap", "locked room/condition", "access control"),
    "selection": ("selected installation", "valve opened", "room chosen for use", "service authorized"),
    "enactment": ("installed outcome", "outlet flow", "room in use", "deployed service"),
}


def describe_engineering_crosswalk(concept: str | None = None) -> dict[str, Any]:
    """Return conceptual vocabulary, not inferred state or actual equivalence."""
    if concept is not None and not isinstance(concept, str):
        raise ValueError("concept must be a string or unknown")
    row = _ENGINEERING_CROSSWALK.get(concept)
    return {
        "concept": concept,
        "status": "CONCEPTUAL_LABELS_ONLY" if row is not None else "UNKNOWN_NO_DATA",
        "labels": dict(zip(("floor", "tank", "house", "data_center"), row)) if row is not None else {},
        "state_equivalence_verified": False,
        "state_conversion_performed": False,
        "personal_mapping_performed": False,
        **_no_authority(),
    }


def describe_aggregate_test_declarations(*, repeated_observations: bool | None = None,
                                         cross_day_coverage: bool | None = None,
                                         cross_context_coverage: bool | None = None,
                                         independent_measurements: bool | None = None,
                                         robust_under_load: bool | None = None,
                                         alternative_explanations_excluded: bool | None = None) -> dict[str, Any]:
    """Summarize declared test coverage for non-personal technical systems."""
    criteria = _flags({
        "repeated_observations": repeated_observations,
        "cross_day_coverage": cross_day_coverage,
        "cross_context_coverage": cross_context_coverage,
        "independent_measurements": independent_measurements,
        "robust_under_load": robust_under_load,
        "alternative_explanations_excluded": alternative_explanations_excluded,
    })
    if "DECLARED_ABSENT" in criteria.values():
        status = "DECLARED_CRITERION_UNMET"
    elif "UNKNOWN_NO_DATA" in criteria.values():
        status = "UNKNOWN_NO_DATA"
    else:
        status = "ALL_CRITERIA_DECLARED_NOT_VALIDATED"
    return {
        "criteria": criteria,
        "status": status,
        "aggregate_verified": False,
        "promotion_performed": False,
        "personal_aggregate_computed": False,
        **_no_authority(),
    }


def describe_packet_non_inference(packet_count: int | None = None) -> dict[str, Any]:
    """A communication count is never proof of love, consent or permission.

    This guard accepts no message content or person identifiers and performs no
    personal assessment regardless of the count.
    """
    if packet_count is not None and (type(packet_count) is not int or packet_count < 0):
        raise ValueError("packet count must be a nonnegative integer or unknown")
    if packet_count is None:
        status = "UNKNOWN_NO_DATA"
    elif packet_count == 0:
        status = "NO_PACKETS_DECLARED"
    elif packet_count == 1:
        status = "SINGLE_PACKET_NOT_PROOF"
    else:
        status = "MULTIPLE_PACKETS_NOT_PROOF"
    return {
        "packet_count": packet_count,
        "status": status,
        "love_established": False,
        "relationship_state_promoted": False,
        "private_feelings_inferred": False,
        **_no_authority(),
    }


def describe_engineering_evidence_review(*, repeated: bool | None = None,
                                         cross_day: bool | None = None,
                                         cross_context: bool | None = None,
                                         independent_source_contribution: bool | None = None,
                                         measurement_coherence: bool | None = None,
                                         load_robustness: bool | None = None,
                                         local_explanation_excluded: bool | None = None) -> dict[str, Any]:
    """Review declared coverage for non-personal equipment/software testing."""
    criteria = _flags({
        "repeated": repeated, "cross_day": cross_day, "cross_context": cross_context,
        "independent_source_contribution": independent_source_contribution,
        "measurement_coherence": measurement_coherence,
        "load_robustness": load_robustness,
        "local_explanation_excluded": local_explanation_excluded,
    })
    if "DECLARED_ABSENT" in criteria.values():
        status = "DOCUMENTATION_CRITERION_UNMET"
    elif "UNKNOWN_NO_DATA" in criteria.values():
        status = "UNKNOWN_NO_DATA"
    else:
        status = "DECLARED_REVIEW_CRITERIA_MET_NOT_VALIDATED"
    return {"criteria": criteria, "status": status,
            "evidence_promoted": False, "review_performed": False, **_no_authority()}


def describe_engineering_review_pipeline(*, decode: bool | None = None,
                                           routing: bool | None = None,
                                           observation: bool | None = None,
                                           baseline: bool | None = None,
                                           aggregate_check: bool | None = None,
                                           review: bool | None = None) -> dict[str, Any]:
    """Describe the documentation order of a non-personal technical pipeline."""
    stages = _flags({"decode": decode, "routing": routing, "observation": observation,
                     "baseline": baseline, "aggregate_check": aggregate_check, "review": review})
    prefix_complete = True
    unsupported = []
    for name, declaration in stages.items():
        if declaration == "DECLARED_PRESENT" and not prefix_complete:
            unsupported.append(name)
        if declaration != "DECLARED_PRESENT":
            prefix_complete = False
    if unsupported:
        status = "LATER_STAGE_WITH_UNESTABLISHED_PREDECESSOR"
    elif "DECLARED_ABSENT" in stages.values():
        status = "DECLARED_INCOMPLETE"
    elif "UNKNOWN_NO_DATA" in stages.values():
        status = "UNKNOWN_NO_DATA"
    else:
        status = "ALL_STAGES_DECLARED_NOT_EXECUTED"
    return {"stages": stages, "unsupported_later_stages": unsupported, "status": status,
            "pipeline_executed": False, "evidence_promoted": False, **_no_authority()}


def describe_engineering_pre_event_provenance(*, snapshot_tick: int | None = None,
                                              event_tick: int | None = None,
                                              causal_independence: bool | None = None,
                                              matching_clock_basis: bool | None = None) -> dict[str, Any]:
    """Guard causal chronology for historical equipment/software test records."""
    for tick in (snapshot_tick, event_tick):
        if tick is not None and (type(tick) is not int or tick < 0):
            raise ValueError("ticks must be nonnegative integers or unknown")
    declarations = _flags({"causal_independence": causal_independence,
                           "matching_clock_basis": matching_clock_basis})
    if causal_independence is False or matching_clock_basis is False:
        status = "DECLARED_PROVENANCE_BLOCKED"
    elif matching_clock_basis is not True or snapshot_tick is None or event_tick is None:
        status = "UNKNOWN_NO_DATA"
    elif snapshot_tick >= event_tick:
        status = "NOT_STRICTLY_PRE_EVENT"
    elif causal_independence is not True:
        status = "UNKNOWN_NO_DATA"
    else:
        status = "DECLARED_PRE_EVENT_CHRONOLOGY_NOT_VERIFIED"
    return {"snapshot_tick": snapshot_tick, "event_tick": event_tick,
            "declarations": declarations, "status": status,
            "anchor_created": False, "calibration_performed": False, **_no_authority()}


def describe_engineering_occurrence_documentation(*, occurrence_observed: bool | None = None,
                                                   provenance_valid: bool | None = None,
                                                   pre_event_context_valid: bool | None = None,
                                                   matching_test_scope: bool | None = None,
                                                   blocking_condition_absent: bool | None = None) -> dict[str, Any]:
    """Describe declared documentation coverage for a non-personal technical test."""
    criteria = _flags({"occurrence_observed": occurrence_observed,
                       "provenance_valid": provenance_valid,
                       "pre_event_context_valid": pre_event_context_valid,
                       "matching_test_scope": matching_test_scope,
                       "blocking_condition_absent": blocking_condition_absent})
    if "DECLARED_ABSENT" in criteria.values():
        status = "DECLARED_OCCURRENCE_REVIEW_BLOCKED"
    elif "UNKNOWN_NO_DATA" in criteria.values():
        status = "UNKNOWN_NO_DATA"
    else:
        status = "DECLARED_OCCURRENCE_REVIEW_CRITERIA_MET_NOT_VERIFIED"
    return {"criteria": criteria, "status": status, "anchor_created": False,
            "threshold_bound": None, "calibration_performed": False, **_no_authority()}


def describe_engineering_non_occurrence_documentation(*,
        non_occurrence_observed: bool | None = None,
        provenance_valid: bool | None = None,
        clean_test_opportunity: bool | None = None,
        relevant_scope: bool | None = None,
        test_input_observed: bool | None = None,
        sufficient_window: bool | None = None,
        blocking_condition_absent: bool | None = None,
        equipment_available: bool | None = None,
        outcome_observable: bool | None = None,
        safe_test_conditions: bool | None = None) -> dict[str, Any]:
    """Describe a documented non-personal test, never infer absence from silence."""
    criteria = _flags({
        "non_occurrence_observed": non_occurrence_observed,
        "provenance_valid": provenance_valid,
        "clean_test_opportunity": clean_test_opportunity,
        "relevant_scope": relevant_scope,
        "test_input_observed": test_input_observed,
        "sufficient_window": sufficient_window,
        "blocking_condition_absent": blocking_condition_absent,
        "equipment_available": equipment_available,
        "outcome_observable": outcome_observable,
        "safe_test_conditions": safe_test_conditions,
    })
    if "DECLARED_ABSENT" in criteria.values():
        status = "DECLARED_NON_OCCURRENCE_REVIEW_BLOCKED"
    elif "UNKNOWN_NO_DATA" in criteria.values():
        status = "UNKNOWN_NO_DATA"
    else:
        status = "DECLARED_NON_OCCURRENCE_REVIEW_CRITERIA_MET_NOT_VERIFIED"
    return {"criteria": criteria, "status": status, "anchor_created": False,
            "threshold_bound": None, "calibration_performed": False,
            "absence_inferred_from_silence": False, **_no_authority()}


def describe_engineering_test_gate(*, gate_active: bool | None = None,
                                  gate_prevented_test: bool | None = None,
                                  occurrence_observed: bool | None = None) -> dict[str, Any]:
    """Describe a non-personal equipment/software test gate without calibration."""
    declarations = _flags({"gate_active": gate_active,
                           "gate_prevented_test": gate_prevented_test,
                           "occurrence_observed": occurrence_observed})
    if (gate_prevented_test is True and
            (gate_active is False or occurrence_observed is True)):
        status = "CONTRADICTORY_DECLARATIONS"
    elif gate_active is True and gate_prevented_test is True:
        status = "DECLARED_GATE_CENSORED"
    elif gate_active is False and gate_prevented_test is False:
        status = "NO_GATE_DECLARED_NOT_VALIDATED"
    else:
        status = "UNKNOWN_NO_DATA"
    return {"declarations": declarations, "status": status,
            "capacity_inferred": False, "threshold_bound": None,
            "calibration_performed": False, **_no_authority()}


def describe_engineering_test_record_exclusion(*, provenance_valid: bool | None = None,
        directly_observed: bool | None = None, matching_test_scope: bool | None = None,
        test_authorized: bool | None = None, safe_test_conditions: bool | None = None,
        blocking_gate_absent: bool | None = None) -> dict[str, Any]:
    """Exclude invalid non-personal technical records from documentation review."""
    criteria = _flags({"provenance_valid": provenance_valid, "directly_observed": directly_observed,
        "matching_test_scope": matching_test_scope, "test_authorized": test_authorized,
        "safe_test_conditions": safe_test_conditions, "blocking_gate_absent": blocking_gate_absent})
    excluded = [key for key, value in criteria.items() if value == "DECLARED_ABSENT"]
    if excluded:
        status = "DECLARED_RECORD_EXCLUDED"
    elif "UNKNOWN_NO_DATA" in criteria.values():
        status = "UNKNOWN_NO_DATA"
    else:
        status = "DECLARED_REVIEW_CRITERIA_MET_NOT_VERIFIED"
    return {"criteria": criteria, "exclusion_reasons": excluded, "status": status,
            "anchor_created": False, "calibration_performed": False, **_no_authority()}


def describe_engineering_context_compatibility(*,
        left: tuple[str | None, str | None, str | None, str | None] | None = None,
        right: tuple[str | None, str | None, str | None, str | None] | None = None) -> dict[str, Any]:
    """Compare non-personal technical context labels, without pooling measurements."""
    names = ("environment", "operating_mode", "measurement_unit", "configuration_version")
    def normalize(value):
        if value is None:
            return (None,) * len(names)
        if type(value) is not tuple or len(value) != len(names):
            raise ValueError("context must be a four-element tuple or unknown")
        if any(v is not None and (type(v) is not str or not v.strip()) for v in value):
            raise ValueError("context labels must be nonblank strings or unknown")
        return value
    a, b = normalize(left), normalize(right)
    differences = [k for k, x, y in zip(names, a, b) if x is not None and y is not None and x != y]
    missing = [k for k, x, y in zip(names, a, b) if x is None or y is None]
    status = ("DECLARED_CONTEXTS_DIFFER" if differences else "UNKNOWN_NO_DATA" if missing
              else "DECLARED_CONTEXT_LABELS_MATCH_NOT_VERIFIED")
    return {"status": status, "differences": differences, "missing": missing,
            "pooling_performed": False, "threshold_bound": None,
            "calibration_performed": False, **_no_authority()}


def describe_engineering_historical_configuration(*,
        historical_config: str | None = None,
        historical_schema: str | None = None,
        current_config: str | None = None,
        event_time_provenance: bool | None = None) -> dict[str, Any]:
    """Separate declared event-time technical configuration from present labels."""
    for label in (historical_config, historical_schema, current_config):
        if label is not None and (type(label) is not str or not label.strip()):
            raise ValueError("version labels must be nonblank strings or unknown")
    declarations = _flags({"event_time_provenance": event_time_provenance})
    if event_time_provenance is False:
        status = "DECLARED_EVENT_TIME_PROVENANCE_BLOCKED"
    elif event_time_provenance is not True or historical_config is None or historical_schema is None:
        status = "UNKNOWN_NO_DATA"
    else:
        status = "HISTORICAL_VERSION_DECLARED_NOT_VERIFIED"
    return {"status": status, "historical_config": historical_config,
            "historical_schema": historical_schema, "current_config": current_config,
            "declarations": declarations, "historical_version_verified": False,
            "current_version_substituted": False, "threshold_bound": None,
            "calibration_performed": False, **_no_authority()}


def describe_engineering_run_local_category(*,
        source_schema: str | None = None, source_category: str | None = None,
        run_schema: str | None = None, proposed_category: str | None = None,
        mapping_supported: bool | None = None) -> dict[str, Any]:
    """Review explicit category labels for a non-personal technical record."""
    labels = {"source_schema": source_schema, "source_category": source_category,
              "run_schema": run_schema, "proposed_category": proposed_category}
    for label in labels.values():
        if label is not None and (type(label) is not str or not label.strip()):
            raise ValueError("category and version labels must be nonblank strings or unknown")
    declarations = _flags({"mapping_supported": mapping_supported})
    if mapping_supported is False:
        status = "DECLARED_MAPPING_BLOCKED"
    elif mapping_supported is not True or any(v is None for v in labels.values()):
        status = "UNKNOWN_NO_DATA"
    else:
        status = "RUN_LOCAL_MAPPING_DECLARED_NOT_VERIFIED"
    return {"labels": labels, "declarations": declarations, "status": status,
            "source_rewritten": False, "category_applied": False, "threshold_bound": None,
            "calibration_performed": False, **_no_authority()}


def describe_engineering_limit_order(*, limits: tuple[int | None, ...] | None = None,
                                     comparable_scope: bool | None = None) -> dict[str, Any]:
    """Inspect declared equipment test limits without fitting or correcting them."""
    declarations = _flags({"comparable_scope": comparable_scope})
    if limits is not None and (type(limits) is not tuple or
            any(v is not None and (type(v) is not int or v < 0) for v in limits)):
        raise ValueError("limits must be a tuple of nonnegative integers or unknown")
    inversions = []
    if comparable_scope is False:
        status = "DECLARED_INCOMPARABLE_SCOPE"
    elif comparable_scope is not True or limits is None or len(limits) < 2:
        status = "UNKNOWN_NO_DATA"
    else:
        inversions = [(i, i + 1) for i in range(len(limits) - 1)
                      if limits[i] is not None and limits[i + 1] is not None
                      and limits[i] > limits[i + 1]]
        status = ("DECLARED_ORDER_VIOLATION" if inversions else
                  "UNKNOWN_NO_DATA" if None in limits else
                  "DECLARED_NONDECREASING_NOT_VERIFIED")
    return {"limits": limits, "declarations": declarations, "inversions": inversions,
            "status": status, "monotonicity_correction_applied": False,
            "calibration_performed": False, **_no_authority()}


def describe_engineering_hysteresis_limits(*, startup: int | None = None,
        maintenance: int | None = None, restart: int | None = None,
        higher_load: int | None = None, matching_unit_and_config: bool | None = None) -> dict[str, Any]:
    """Keep explicitly declared equipment operating limits separate."""
    limits = {"startup": startup, "maintenance": maintenance,
              "restart": restart, "higher_load": higher_load}
    if any(v is not None and (type(v) is not int or v < 0) for v in limits.values()):
        raise ValueError("limits must be nonnegative integers or unknown")
    declarations = _flags({"matching_unit_and_config": matching_unit_and_config})
    if matching_unit_and_config is False:
        status = "DECLARED_INCOMPARABLE_SCOPE"
    elif matching_unit_and_config is not True or any(v is None for v in limits.values()):
        status = "UNKNOWN_NO_DATA"
    else:
        status = "SEPARATE_LIMITS_DECLARED_NOT_VERIFIED"
    return {"limits": limits, "declarations": declarations, "status": status,
            "limits_derived": False, "ratchet_updated": False,
            "calibration_performed": False, **_no_authority()}


def describe_engineering_test_milestones(*, first_recorded_occurrence: bool | None = None,
        historical_provenance_valid: bool | None = None, current_retest_passed: bool | None = None,
        current_provenance_valid: bool | None = None) -> dict[str, Any]:
    """Separate historical equipment records from current retest declarations."""
    declarations = _flags({"first_recorded_occurrence": first_recorded_occurrence,
        "historical_provenance_valid": historical_provenance_valid,
        "current_retest_passed": current_retest_passed,
        "current_provenance_valid": current_provenance_valid})
    def review(observed, provenance):
        if provenance is False:
            return "DECLARED_PROVENANCE_BLOCKED"
        if provenance is not True or observed is None:
            return "UNKNOWN_NO_DATA"
        return "DECLARED_PRESENT_NOT_VERIFIED" if observed else "DECLARED_ABSENT_NOT_VERIFIED"
    return {"declarations": declarations,
            "historical_status": review(first_recorded_occurrence, historical_provenance_valid),
            "current_status": review(current_retest_passed, current_provenance_valid),
            "anchor_created": False, "qualification_verified": False,
            "calibration_performed": False, **_no_authority()}


def describe_engineering_daily_category_review(*, original_category: str | None = None,
        proposed_category: str | None = None, same_day: bool | None = None,
        run_schema_validated: bool | None = None, mapping_supported: bool | None = None) -> dict[str, Any]:
    """Review declared current-day non-personal technical record categories."""
    for label in (original_category, proposed_category):
        if label is not None and (type(label) is not str or not label.strip()):
            raise ValueError("categories must be nonblank strings or unknown")
    declarations = _flags({"same_day": same_day, "run_schema_validated": run_schema_validated,
                           "mapping_supported": mapping_supported})
    if "DECLARED_ABSENT" in declarations.values():
        status = "DECLARED_REVIEW_BLOCKED"
    elif "UNKNOWN_NO_DATA" in declarations.values() or original_category is None or proposed_category is None:
        status = "UNKNOWN_NO_DATA"
    else:
        status = "DECLARED_DAILY_REVIEW_CRITERIA_MET_NOT_VERIFIED"
    return {"original_category": original_category, "proposed_category": proposed_category,
            "declarations": declarations, "status": status, "category_applied": False,
            "source_rewritten": False, "calibration_performed": False, **_no_authority()}


def describe_engineering_estimate_provenance(*, estimate: int | None = None,
        confidence_label: str | None = None, provenance_id: str | None = None,
        provenance_valid: bool | None = None) -> dict[str, Any]:
    """Preserve declared technical estimate and confidence as independent metadata."""
    if estimate is not None and (type(estimate) is not int or estimate < 0):
        raise ValueError("estimate must be a nonnegative integer or unknown")
    if confidence_label is not None and confidence_label not in ("LOW", "MEDIUM", "HIGH"):
        raise ValueError("confidence must be LOW, MEDIUM, HIGH or unknown")
    if provenance_id is not None and (type(provenance_id) is not str or not provenance_id.strip()):
        raise ValueError("provenance identifier must be a nonblank string or unknown")
    declarations = _flags({"provenance_valid": provenance_valid})
    if provenance_valid is False:
        status = "DECLARED_PROVENANCE_BLOCKED"
    elif provenance_valid is not True or any(v is None for v in (estimate, confidence_label, provenance_id)):
        status = "UNKNOWN_NO_DATA"
    else:
        status = "ESTIMATE_AND_CONFIDENCE_DECLARED_NOT_VERIFIED"
    return {"estimate": estimate, "confidence_label": confidence_label,
            "provenance_id": provenance_id, "declarations": declarations, "status": status,
            "confidence_computed": False, "probability_inferred": False,
            "calibration_performed": False, "persisted": False, **_no_authority()}


def describe_engineering_run_local_output(*, run_id: str | None = None,
        persistence_requested: bool | None = None, review_completed: bool | None = None) -> dict[str, Any]:
    """Describe a technical run's output scope; never write or promote it."""
    if run_id is not None and (type(run_id) is not str or not run_id.strip()):
        raise ValueError("run identifier must be nonblank or unknown")
    declarations = _flags({"persistence_requested": persistence_requested,
                           "review_completed": review_completed})
    if run_id is None:
        status = "UNKNOWN_NO_DATA"
    elif persistence_requested is True:
        status = "SEPARATE_PERSISTENCE_REVIEW_REQUIRED" if review_completed is not True else "REVIEW_DECLARED_NOT_PROMOTED"
    else:
        status = "RUN_LOCAL_ONLY"
    return {"run_id": run_id, "scope": "RUN_LOCAL" if run_id is not None else "UNKNOWN_NO_DATA",
            "declarations": declarations, "status": status, "persisted": False,
            "promoted": False, **_no_authority()}


def describe_engineering_historical_test_levels(*, historical_level: int | None = None,
        current_level: int | None = None, historical_record_valid: bool | None = None,
        current_retest_valid: bool | None = None) -> dict[str, Any]:
    """Keep non-personal historical test results apart from current retest results."""
    for value in (historical_level, current_level):
        if value is not None and (type(value) is not int or value < 0):
            raise ValueError("test levels must be nonnegative integers or unknown")
    declarations = _flags({"historical_record_valid": historical_record_valid,
                           "current_retest_valid": current_retest_valid})
    def describe(value: int | None, valid: bool | None) -> str:
        if valid is False:
            return "DECLARED_RECORD_BLOCKED"
        if valid is not True or value is None:
            return "UNKNOWN_NO_DATA"
        return "TEST_LEVEL_DECLARED_NOT_VERIFIED"
    return {"historical_level": historical_level, "current_level": current_level,
            "historical_status": describe(historical_level, historical_record_valid),
            "current_status": describe(current_level, current_retest_valid),
            "declarations": declarations, "current_qualification_inferred": False,
            "level_extrapolated": False, **_no_authority()}


def describe_engineering_historical_record_provenance(*, record_id: str | None = None,
        provenance_class: str | None = None, record_valid: bool | None = None) -> dict[str, Any]:
    """Preserve a technical test record's declared provenance without promotion."""
    if record_id is not None and (type(record_id) is not str or not record_id.strip()):
        raise ValueError("record identifier must be nonblank or unknown")
    if provenance_class is not None and provenance_class not in (
            "DIRECT_ARCHIVAL_RECORD", "RECALLED_RECORD", "DERIVED_RECONSTRUCTION", "UNKNOWN"):
        raise ValueError("unsupported declared provenance class")
    declarations = _flags({"record_valid": record_valid})
    if record_valid is False:
        status = "DECLARED_RECORD_BLOCKED"
    elif record_valid is not True or record_id is None or provenance_class in (None, "UNKNOWN"):
        status = "UNKNOWN_NO_DATA"
    else:
        status = "PROVENANCE_CLASS_DECLARED_NOT_VERIFIED"
    return {"record_id": record_id, "provenance_class": provenance_class or "UNKNOWN",
            "status": status, "declarations": declarations, "source_promoted": False,
            "precision_inferred": False, **_no_authority()}


def describe_engineering_historical_record_authority(*, historical_observation: bool | None = None,
        current_authorization: bool | None = None, matching_scope: bool | None = None) -> dict[str, Any]:
    """Keep an equipment/software test observation independent of current authorization."""
    declarations = _flags({"historical_observation": historical_observation,
                           "current_authorization": current_authorization,
                           "matching_scope": matching_scope})
    if current_authorization is False or matching_scope is False:
        status = "CURRENT_USE_BLOCKED"
    elif current_authorization is not True or matching_scope is not True:
        status = "UNKNOWN_NO_DATA"
    else:
        status = "CURRENT_AUTHORIZATION_DECLARED_NOT_GRANTED"
    return {"declarations": declarations, "status": status,
            "historical_observation_grants_authority": False,
            "current_use_authorized": False, **_no_authority()}


def describe_engineering_unknown_threshold_bounds(*, lower_bound: int | None = None,
        upper_bound: int | None = None, compatible_bounds: bool | None = None) -> dict[str, Any]:
    """Expose only declared bounds for an unknown non-personal technical threshold."""
    for value in (lower_bound, upper_bound):
        if value is not None and (type(value) is not int or value < 0):
            raise ValueError("bounds must be nonnegative integers or unknown")
    declarations = _flags({"compatible_bounds": compatible_bounds})
    interval = None
    if compatible_bounds is False or (lower_bound is not None and upper_bound is not None
                                      and lower_bound > upper_bound):
        status = "DECLARED_BOUNDS_BLOCKED"
    elif compatible_bounds is not True or lower_bound is None or upper_bound is None:
        status = "UNKNOWN_NO_DATA"
    else:
        status = "DECLARED_INTERVAL_NOT_CALIBRATED"
        interval = (lower_bound, upper_bound)
    return {"lower_bound": lower_bound, "upper_bound": upper_bound,
            "declared_interval": interval, "status": status, "declarations": declarations,
            "threshold": None, "center": None, "calibration_performed": False,
            "confidence_computed": False, **_no_authority()}


def describe_engineering_precision_guard(*, ordinal_range: tuple[int, int] | None = None,
        compatible_measurement: bool | None = None) -> dict[str, Any]:
    """Describe an ordinal equipment/software test range without inventing precision."""
    if ordinal_range is not None and (
            type(ordinal_range) is not tuple or len(ordinal_range) != 2
            or any(type(v) is not int or v < 0 for v in ordinal_range)
            or ordinal_range[0] > ordinal_range[1]):
        raise ValueError("ordinal range must be an ordered pair of nonnegative integers")
    declarations = _flags({"compatible_measurement": compatible_measurement})
    if compatible_measurement is False:
        status = "MEASUREMENT_COMPATIBILITY_BLOCKED"
    elif ordinal_range is None:
        status = "UNKNOWN_NO_DATA"
    else:
        status = "ORDINAL_RANGE_ONLY_NOT_CALIBRATED"
    return {"ordinal_range": ordinal_range, "declarations": declarations, "status": status,
            "numeric_center": None, "threshold_vector": None, "threshold_fitted": False,
            **_no_authority()}


def describe_engineering_adjacent_category_guard(*, reference_category: str | None = None,
        target_category: str | None = None, adjacent_in_schema: bool | None = None,
        compatible_context: bool | None = None, transfer_blocked: bool | None = None) -> dict[str, Any]:
    """Document technical schema adjacency without transferring evidence or values."""
    for value in (reference_category, target_category):
        if value is not None and (type(value) is not str or not value.strip()):
            raise ValueError("category must be nonblank or unknown")
    declarations = _flags({"adjacent_in_schema": adjacent_in_schema,
                           "compatible_context": compatible_context,
                           "transfer_blocked": transfer_blocked})
    if (transfer_blocked is True or adjacent_in_schema is False or compatible_context is False
            or (reference_category is not None and reference_category == target_category)):
        status = "DECLARED_ADJACENCY_BLOCKED"
    elif (reference_category is None or target_category is None or adjacent_in_schema is not True
          or compatible_context is not True or transfer_blocked is not False):
        status = "UNKNOWN_NO_DATA"
    else:
        status = "TECHNICAL_ADJACENCY_DECLARED_NOT_VERIFIED"
    return {"reference_category": reference_category, "target_category": target_category,
            "declarations": declarations, "status": status, "threshold_transferred": False,
            "category_inferred": False, "next_action_recommended": False, **_no_authority()}


def describe_engineering_version_review(*, baseline_version: str | None = None,
        candidate_version: str | None = None, new_evidence_valid: bool | None = None,
        back_check_passed: bool | None = None) -> dict[str, Any]:
    """Document a technical version review without updating history."""
    for value in (baseline_version, candidate_version):
        if value is not None and (type(value) is not str or not value.strip()):
            raise ValueError("version must be nonblank or unknown")
    declarations = _flags({"new_evidence_valid": new_evidence_valid,
                           "back_check_passed": back_check_passed})
    if (new_evidence_valid is False or back_check_passed is False
            or (baseline_version is not None and baseline_version == candidate_version)):
        status = "VERSION_REVIEW_BLOCKED"
    elif (baseline_version is None or candidate_version is None or new_evidence_valid is not True
          or back_check_passed is not True):
        status = "UNKNOWN_NO_DATA"
    else:
        status = "VERSION_REVIEW_DECLARED_NOT_PROMOTED"
    return {"baseline_version": baseline_version, "candidate_version": candidate_version,
            "status": status, "declarations": declarations, "prior_output_rewritten": False,
            "version_persisted": False, "promoted": False, **_no_authority()}


def describe_engineering_independent_backcheck(*, output_id: str | None = None,
        validation_id: str | None = None, independent_record: bool | None = None,
        review_passed: bool | None = None) -> dict[str, Any]:
    """Describe a technical validation declaration, not an actual validation."""
    for value in (output_id, validation_id):
        if value is not None and (type(value) is not str or not value.strip()):
            raise ValueError("record identifier must be nonblank or unknown")
    declarations = _flags({"independent_record": independent_record, "review_passed": review_passed})
    if (independent_record is False or review_passed is False
            or (output_id is not None and output_id == validation_id)):
        status = "BACKCHECK_BLOCKED"
    elif (output_id is None or validation_id is None or independent_record is not True
          or review_passed is not True):
        status = "UNKNOWN_NO_DATA"
    else:
        status = "BACKCHECK_DECLARED_NOT_VERIFIED"
    return {"output_id": output_id, "validation_id": validation_id,
            "status": status, "declarations": declarations,
            "validation_performed": False, "promotion_authorized": False, **_no_authority()}


def describe_engineering_schema_stability(*, baseline_definition: str | None = None,
        candidate_definition: str | None = None, measurement_changed: bool | None = None,
        repeated_conflict: bool | None = None) -> dict[str, Any]:
    """Describe stability of non-personal technical category definitions."""
    for value in (baseline_definition, candidate_definition):
        if value is not None and (type(value) is not str or not value.strip()):
            raise ValueError("definition identifier must be nonblank or unknown")
    declarations = _flags({"measurement_changed": measurement_changed,
                           "repeated_conflict": repeated_conflict})
    if (repeated_conflict is True or (baseline_definition is not None
            and candidate_definition is not None and baseline_definition != candidate_definition)):
        status = "SEPARATE_SCHEMA_REVIEW_REQUIRED"
    elif (baseline_definition is None or candidate_definition is None
          or repeated_conflict is not False or measurement_changed is None):
        status = "UNKNOWN_NO_DATA"
    else:
        status = "DEFINITION_UNCHANGED_AS_DECLARED"
    return {"baseline_definition": baseline_definition, "candidate_definition": candidate_definition,
            "status": status, "declarations": declarations, "schema_rewritten": False,
            "category_reassigned": False, "measurement_updated": False, **_no_authority()}


def describe_engineering_schema_review_candidate(*, current_version: str | None = None,
        repeated_conflict: bool | None = None, conflict_record_id: str | None = None) -> dict[str, Any]:
    """Document a technical schema review candidate without applying a change."""
    for value in (current_version, conflict_record_id):
        if value is not None and (type(value) is not str or not value.strip()):
            raise ValueError("version and record identifier must be nonblank or unknown")
    declarations = _flags({"repeated_conflict": repeated_conflict})
    if current_version is None or repeated_conflict is None:
        status = "UNKNOWN_NO_DATA"
    elif repeated_conflict is True:
        status = ("TECHNICAL_SCHEMA_REVIEW_CANDIDATE" if conflict_record_id is not None
                  else "REVIEW_REQUIRED_RECORD_UNRESOLVED")
    else:
        status = "NO_REPEATED_CONFLICT_DECLARED"
    return {"current_version": current_version, "conflict_record_id": conflict_record_id,
            "status": status, "declarations": declarations, "schema_rewritten": False,
            "review_approved": False, "new_version_created": False, **_no_authority()}


def describe_engineering_threshold_authority_separation(*, threshold_met: bool | None = None,
        explicit_authorization_declared: bool | None = None,
        scope_match_declared: bool | None = None) -> dict[str, Any]:
    """Separate non-personal test thresholds from independent authority declarations."""
    declarations = _flags({"threshold_met": threshold_met,
                           "explicit_authorization_declared": explicit_authorization_declared,
                           "scope_match_declared": scope_match_declared})
    if explicit_authorization_declared is False or scope_match_declared is False:
        status = "AUTHORIZATION_BLOCKED_AS_DECLARED"
    elif explicit_authorization_declared is not True or scope_match_declared is not True:
        status = "AUTHORIZATION_UNRESOLVED"
    else:
        status = "AUTHORIZATION_DECLARED_NOT_GRANTED"
    return {"declarations": declarations, "status": status,
            "threshold_establishes_authority": False, "threshold_establishes_consent": False,
            "consent_status": "NOT_EVALUATED", **_no_authority()}


def describe_engineering_promotion_vocabulary(*, declared_outcome: str | None = None,
        record_provenance_valid: bool | None = None) -> dict[str, Any]:
    """Document a declared technical promotion outcome; never perform promotion."""
    allowed = ("VALIDATED_AND_PROMOTED", "NOT_PROMOTED", "FAILED_VALIDATION", "REVIEW_REQUIRED")
    if declared_outcome is not None and (type(declared_outcome) is not str
                                         or declared_outcome not in allowed):
        raise ValueError("unknown promotion outcome")
    declarations = _flags({"record_provenance_valid": record_provenance_valid})
    if record_provenance_valid is False:
        status = "DECLARED_RECORD_BLOCKED"
    elif declared_outcome is None or record_provenance_valid is not True:
        status = "UNKNOWN_NO_DATA"
    else:
        status = "OUTCOME_DECLARED_NOT_VERIFIED"
    return {"declared_outcome": declared_outcome, "status": status, "declarations": declarations,
            "promotion_performed": False, "promotion_verified": False,
            "persisted": False, **_no_authority()}


def describe_engineering_run_prerequisite_guard(*, calibration_complete: bool | None = None,
        minimum_confidence_met: bool | None = None,
        minimum_provenance_met: bool | None = None) -> dict[str, Any]:
    """Check declarations for a non-personal technical test, not a real calibration."""
    flags = {"calibration_complete": calibration_complete,
             "minimum_confidence_met": minimum_confidence_met,
             "minimum_provenance_met": minimum_provenance_met}
    declarations = _flags(flags)
    if any(v is False for v in flags.values()):
        status = "RUN_PREREQUISITE_BLOCKED"
    elif any(v is None for v in flags.values()):
        status = "UNKNOWN_NO_DATA"
    else:
        status = "PREREQUISITES_DECLARED_NOT_VERIFIED"
    return {"declarations": declarations, "status": status, "run_authorized": False,
            "run_validated": False, "confidence_computed": False,
            "provenance_verified": False, **_no_authority()}


def describe_engineering_deferred_control_guard(*, declared_state: str | None = None) -> dict[str, Any]:
    """Keep deferred technical configuration declarations non-operative."""
    deferred = ("DEFERRED", "PENDING", "QUEUED", "CANDIDATE", "NOT_FOR_TODAY")
    active = ("INTEGRATED", "CANONICAL", "MODEL_FIXED", "ACTIVE")
    if declared_state is not None and (type(declared_state) is not str
                                         or declared_state not in deferred + active):
        raise ValueError("unknown technical control state")
    if declared_state in deferred:
        status = "DEFERRED_NON_OPERATIVE"
    elif declared_state in active:
        status = "ACTIVE_STATE_DECLARED_NOT_INSTALLED"
    else:
        status = "UNKNOWN_NO_DATA"
    return {"declared_state": declared_state, "status": status,
            "control_installed": False, "control_activated": False,
            "promotion_performed": False, **_no_authority()}


def describe_engineering_baseline_precedence(*, approved_baseline_id: str | None = None,
        provisional_id: str | None = None, approved_is_later: bool | None = None,
        provisional_requested: bool | None = None) -> dict[str, Any]:
    """Document non-personal configuration precedence without selecting a baseline."""
    for value in (approved_baseline_id, provisional_id):
        if value is not None and (type(value) is not str or not value.strip()):
            raise ValueError("baseline identifiers must be nonblank or unknown")
    declarations = _flags({"approved_is_later": approved_is_later,
                           "provisional_requested": provisional_requested})
    if approved_baseline_id is not None and approved_baseline_id == provisional_id:
        status = "CONFLICTING_BASELINE_IDENTIFIERS"
    elif approved_baseline_id is None or approved_is_later is not True:
        status = "UNKNOWN_NO_DATA"
    elif provisional_requested is True:
        status = "PROVISIONAL_SUBSTITUTION_BLOCKED"
    elif provisional_requested is False:
        status = "APPROVED_PRECEDENCE_DECLARED_NOT_VERIFIED"
    else:
        status = "UNKNOWN_NO_DATA"
    return {"approved_baseline_id": approved_baseline_id, "provisional_id": provisional_id,
            "declarations": declarations, "status": status, "baseline_selected": False,
            "baseline_installed": False, **_no_authority()}


def describe_engineering_daily_record_schema(*, run_day: str | None = None,
        record_day: str | None = None, record_id: str | None = None,
        component: str | None = None, record_status: str | None = None) -> dict[str, Any]:
    """Document a synthetic equipment/software test record without ingesting it."""
    from datetime import date
    for value in (run_day, record_day):
        if value is not None and (type(value) is not str or date.fromisoformat(value).isoformat() != value):
            raise ValueError("day must be an ISO calendar date or unknown")
    for value in (record_id, component):
        if value is not None and (type(value) is not str or not value.strip()):
            raise ValueError("record and component must be nonblank or unknown")
    if record_status is not None and record_status not in ("OBSERVED", "DERIVED", "PENDING", "UNRESOLVED"):
        raise ValueError("unsupported record status")
    if run_day is not None and record_day is not None and run_day != record_day:
        status = "RECORD_DAY_MISMATCH"
    elif any(v is None for v in (run_day, record_day, record_id, component, record_status)):
        status = "UNKNOWN_NO_DATA"
    elif record_status != "OBSERVED":
        status = "NON_OBSERVATION_DECLARATION"
    else:
        status = "OBSERVATION_DECLARED_NOT_VERIFIED"
    return {"run_day": run_day, "record_day": record_day, "record_id": record_id,
            "component": component, "record_status": record_status, "status": status,
            "record_ingested": False, "observation_verified": False, **_no_authority()}


def describe_engineering_daily_measurement_summary(*, declared_maximum: int | None = None,
        configured_limit: int | None = None, day_match: bool | None = None,
        observed_record: bool | None = None) -> dict[str, Any]:
    """Preserve a declared equipment measurement without computing or installing it."""
    for value in (declared_maximum, configured_limit):
        if value is not None and (type(value) is not int or value < 0):
            raise ValueError("measurements must be nonnegative integers or unknown")
    declarations = _flags({"day_match": day_match, "observed_record": observed_record})
    if day_match is False or observed_record is False:
        status = "MEASUREMENT_SUMMARY_BLOCKED"
    elif day_match is not True or observed_record is not True or declared_maximum is None:
        status = "UNKNOWN_NO_DATA"
    else:
        status = "MEASUREMENT_MAXIMUM_DECLARED_NOT_VERIFIED"
    return {"declared_maximum": declared_maximum, "configured_limit": configured_limit,
            "status": status, "declarations": declarations, "maximum_computed": False,
            "configured_limit_changed": False, **_no_authority()}


def describe_engineering_process_dependency_declarations(*, process_active: bool | None = None,
        external_input_present: bool | None = None, independent_operation: bool | None = None,
        matching_test_scope: bool | None = None, unresolved_test_id: str | None = None) -> dict[str, Any]:
    """Document independent software/equipment process declarations without inference."""
    if unresolved_test_id is not None and (type(unresolved_test_id) is not str or not unresolved_test_id.strip()):
        raise ValueError("test identifier must be nonblank or unknown")
    declarations = _flags({"process_active": process_active,
                           "external_input_present": external_input_present,
                           "independent_operation": independent_operation,
                           "matching_test_scope": matching_test_scope})
    if matching_test_scope is False:
        status = "PROCESS_SCOPE_BLOCKED"
    elif matching_test_scope is not True or any(v is None for v in (
            process_active, external_input_present, independent_operation)):
        status = "UNKNOWN_NO_DATA"
    else:
        status = "PROCESS_DECLARATIONS_NOT_VERIFIED"
    return {"declarations": declarations, "unresolved_test_id": unresolved_test_id,
            "status": status, "causality_inferred": False, "next_step_recommended": False,
            "process_state_changed": False, **_no_authority()}


def describe_engineering_unresolved_category_guard(*, descriptive_category: str | None = None,
        comparison_label: str | None = None, proposed_mapping: str | None = None,
        mapping_reviewed: bool | None = None) -> dict[str, Any]:
    """Preserve technical category labels while leaving canonical mapping unresolved."""
    for value in (descriptive_category, comparison_label, proposed_mapping):
        if value is not None and (type(value) is not str or not value.strip()):
            raise ValueError("category labels must be nonblank or unknown")
    declarations = _flags({"mapping_reviewed": mapping_reviewed})
    if mapping_reviewed is False:
        status = "MAPPING_REVIEW_BLOCKED"
    elif mapping_reviewed is not True or proposed_mapping is None or descriptive_category is None:
        status = "UNRESOLVED_PENDING_CALIBRATION"
    else:
        status = "MAPPING_DECLARED_NOT_APPLIED"
    return {"descriptive_category": descriptive_category, "comparison_label": comparison_label,
            "proposed_mapping": proposed_mapping, "canonical_category": None,
            "status": status, "declarations": declarations, "mapping_applied": False,
            "category_inferred": False, **_no_authority()}


def describe_engineering_report_view_separation(*, installed_configuration_report: bool | None = None,
        current_observation_report: bool | None = None, derived_context_report: bool | None = None,
        matching_test_scope: bool | None = None) -> dict[str, Any]:
    """Keep three explicitly declared software/equipment report views independent."""
    declarations = _flags({"installed_configuration_report": installed_configuration_report,
                           "current_observation_report": current_observation_report,
                           "derived_context_report": derived_context_report,
                           "matching_test_scope": matching_test_scope})
    if matching_test_scope is False:
        status = "REPORT_SCOPE_BLOCKED"
    elif matching_test_scope is not True or any(v is None for v in (
            installed_configuration_report, current_observation_report, derived_context_report)):
        status = "UNKNOWN_NO_DATA"
    else:
        status = "REPORT_DECLARATIONS_NOT_VERIFIED"
    return {"declarations": declarations, "status": status, "views_merged": False,
            "configuration_changed": False, "context_derived": False, **_no_authority()}


def describe_engineering_technical_sequence_order(*, step_ordinals: tuple[int, ...] | None = None,
        matching_test_day: bool | None = None) -> dict[str, Any]:
    """Check order of synthetic software/equipment test step ordinals, not personal events."""
    declarations = _flags({"matching_test_day": matching_test_day})
    if step_ordinals is not None and (type(step_ordinals) is not tuple or any(
            type(v) is not int or v < 0 for v in step_ordinals)):
        raise ValueError("step ordinals must be a tuple of nonnegative integers or unknown")
    if matching_test_day is False:
        status = "TEST_DAY_BLOCKED"
    elif matching_test_day is not True or not step_ordinals:
        status = "UNKNOWN_NO_DATA"
    elif any(a >= b for a, b in zip(step_ordinals, step_ordinals[1:])):
        status = "ORDER_UNRESOLVED"
    else:
        status = "ORDER_DECLARED_NOT_VERIFIED"
    return {"step_ordinals": step_ordinals, "declarations": declarations, "status": status,
            "order_rewritten": False, "causality_inferred": False, **_no_authority()}


def describe_engineering_intraday_test_diagnostics(*, restart_count: int | None = None,
        test_trigger_count: int | None = None, operating_seconds: int | None = None,
        matching_test_scope: bool | None = None) -> dict[str, Any]:
    """Preserve declared synthetic equipment test diagnostics, separate from daily settings."""
    declarations = _flags({"matching_test_scope": matching_test_scope})
    counters = {"restart_count": restart_count, "test_trigger_count": test_trigger_count,
                "operating_seconds": operating_seconds}
    if any(v is not None and (type(v) is not int or v < 0) for v in counters.values()):
        raise ValueError("diagnostics must be nonnegative integers or unknown")
    if matching_test_scope is False:
        status = "DIAGNOSTIC_SCOPE_BLOCKED"
    elif matching_test_scope is not True or any(v is None for v in counters.values()):
        status = "UNKNOWN_NO_DATA"
    else:
        status = "DIAGNOSTICS_DECLARED_NOT_VERIFIED"
    return {"counters": counters, "declarations": declarations, "status": status,
            "diagnostics_computed": False, "daily_configuration_changed": False, **_no_authority()}


def describe_engineering_historical_test_context(*, historical_report_available: bool | None = None,
        current_report_available: bool | None = None, comparison_declared: bool | None = None,
        matching_test_scope: bool | None = None) -> dict[str, Any]:
    """Separate historical and current non-personal technical report declarations."""
    declarations = _flags({"historical_report_available": historical_report_available,
                           "current_report_available": current_report_available,
                           "comparison_declared": comparison_declared,
                           "matching_test_scope": matching_test_scope})
    if matching_test_scope is False or historical_report_available is False or current_report_available is False:
        status = "OVERLAY_BLOCKED"
    elif (matching_test_scope is not True or historical_report_available is not True
            or current_report_available is not True or comparison_declared is not True):
        status = "UNKNOWN_NO_DATA"
    else:
        status = "COMPARISON_DECLARED_NOT_VERIFIED"
    return {"declarations": declarations, "status": status, "historical_promoted_to_current": False,
            "comparison_computed": False, **_no_authority()}


def describe_engineering_test_source_horizon(*, archive_revision: int | None = None,
        configuration_revision: int | None = None, packet_revision: int | None = None,
        report_through_revision: int | None = None,
        matching_revision_scope: bool | None = None) -> dict[str, Any]:
    """Check declared comparable synthetic technical source revision horizons."""
    declarations = _flags({"matching_revision_scope": matching_revision_scope})
    horizons = {"archive_revision": archive_revision, "configuration_revision": configuration_revision,
                "packet_revision": packet_revision, "report_through_revision": report_through_revision}
    if any(v is not None and (type(v) is not int or v < 0) for v in horizons.values()):
        raise ValueError("revisions must be nonnegative integers or unknown")
    if matching_revision_scope is False:
        status = "HORIZON_SCOPE_BLOCKED"
    elif matching_revision_scope is not True or any(v is None for v in horizons.values()):
        status = "UNKNOWN_NO_DATA"
    elif (configuration_revision > archive_revision or packet_revision > archive_revision
            or report_through_revision > packet_revision):
        status = "HORIZON_INCONSISTENT"
    elif packet_revision < archive_revision or report_through_revision < archive_revision:
        status = "TECHNICAL_CONTEXT_PARTIAL"
    else:
        status = "HORIZON_DECLARED_NOT_VERIFIED"
    return {"horizons": horizons, "declarations": declarations, "status": status,
            "lock_installed": False, "source_archive_read": False, **_no_authority()}


def describe_engineering_pending_test_packet_guard(*, packet_status: str | None = None,
        receipt_confirmed: bool | None = None, matching_test_scope: bool | None = None) -> dict[str, Any]:
    """Preserve unverified equipment test packet declarations without promotion."""
    if packet_status is not None and (type(packet_status) is not str or packet_status not in (
            "PENDING", "UNRESOLVED", "OBSERVED", "DERIVED")):
        raise ValueError("unsupported test packet status")
    declarations = _flags({"receipt_confirmed": receipt_confirmed,
                           "matching_test_scope": matching_test_scope})
    if matching_test_scope is False:
        status = "PACKET_SCOPE_BLOCKED"
    elif matching_test_scope is not True or packet_status is None:
        status = "UNKNOWN_NO_DATA"
    elif packet_status == "PENDING":
        status = "PENDING_NOT_PROMOTED"
    elif packet_status == "UNRESOLVED":
        status = "UNRESOLVED"
    elif packet_status == "OBSERVED" and receipt_confirmed is not True:
        status = "OBSERVATION_UNCONFIRMED"
    else:
        status = "PACKET_DECLARED_NOT_VERIFIED"
    return {"packet_status": packet_status, "declarations": declarations, "status": status,
            "packet_promoted": False, "receipt_inferred": False, **_no_authority()}


def describe_engineering_declared_equipment_envelope(*, envelope_label: str | None = None,
        test_gate_open: bool | None = None, matching_test_scope: bool | None = None) -> dict[str, Any]:
    """Record a declared equipment test envelope label without deriving a classification."""
    if envelope_label is not None and (type(envelope_label) is not str or envelope_label not in (
            "BELOW_RANGE", "WITHIN_RANGE", "NEW_OUTPUT_REPORTED", "EDGE_TEST",
            "OUTSIDE_EVIDENCE", "GATE_LIMITED")):
        raise ValueError("unsupported equipment envelope label")
    declarations = _flags({"test_gate_open": test_gate_open, "matching_test_scope": matching_test_scope})
    if matching_test_scope is False or test_gate_open is False or envelope_label == "GATE_LIMITED":
        status = "ENVELOPE_BLOCKED"
    elif matching_test_scope is not True or test_gate_open is not True or envelope_label is None:
        status = "UNKNOWN_NO_DATA"
    else:
        status = "ENVELOPE_LABEL_NOT_VERIFIED"
    return {"envelope_label": envelope_label, "declarations": declarations, "status": status,
            "classification_inferred": False, "operating_limits_changed": False,
            "safety_clearance_granted": False, **_no_authority()}


def describe_engineering_test_documentation_execution_separation(*,
        procedure_documented: bool | None = None, equipment_execution_reported: bool | None = None,
        matching_test_scope: bool | None = None) -> dict[str, Any]:
    """Keep a non-personal test document and reported equipment execution separate."""
    declarations = _flags({"procedure_documented": procedure_documented,
                           "equipment_execution_reported": equipment_execution_reported,
                           "matching_test_scope": matching_test_scope})
    if matching_test_scope is False:
        status = "DOCUMENTATION_SCOPE_BLOCKED"
    elif matching_test_scope is not True or procedure_documented is None or equipment_execution_reported is None:
        status = "UNKNOWN_NO_DATA"
    else:
        status = "SEPARATE_DECLARATIONS_NOT_VERIFIED"
    return {"declarations": declarations, "status": status,
            "execution_inferred": False, "documentation_inferred": False, **_no_authority()}


def describe_engineering_equipment_pulse_declarations(*, phases: tuple[str, ...] | None = None,
        external_pulse_reported: bool | None = None, independent_operation_reported: bool | None = None,
        matching_test_scope: bool | None = None) -> dict[str, Any]:
    """Retain synthetic equipment pulse-test declarations, without classifying behavior."""
    if phases is not None and (type(phases) is not tuple or any(type(v) is not str or v not in (
            "BASELINE", "PULSE", "EXTERNAL_INPUT", "HOLD", "DECAY") for v in phases)):
        raise ValueError("unsupported equipment pulse-test phase")
    declarations = _flags({"external_pulse_reported": external_pulse_reported,
                           "independent_operation_reported": independent_operation_reported,
                           "matching_test_scope": matching_test_scope})
    if matching_test_scope is False:
        status = "PULSE_SCOPE_BLOCKED"
    elif (matching_test_scope is not True or not phases or external_pulse_reported is None
            or independent_operation_reported is None):
        status = "UNKNOWN_NO_DATA"
    else:
        status = "PULSE_DECLARATIONS_NOT_VERIFIED"
    return {"phases": phases, "declarations": declarations, "status": status,
            "classifier_applied": False, "causality_inferred": False,
            "phase_order_changed": False, **_no_authority()}


def describe_engineering_equipment_duration_separation(*, raw_run_seconds: int | None = None,
        externally_driven_seconds: int | None = None,
        matching_test_scope: bool | None = None) -> dict[str, Any]:
    """Preserve independent declared equipment run durations, without adjustment."""
    declarations = _flags({"matching_test_scope": matching_test_scope})
    if any(v is not None and (type(v) is not int or v < 0) for v in (
            raw_run_seconds, externally_driven_seconds)):
        raise ValueError("durations must be nonnegative integers or unknown")
    if matching_test_scope is False:
        status = "DURATION_SCOPE_BLOCKED"
    elif matching_test_scope is not True or raw_run_seconds is None or externally_driven_seconds is None:
        status = "UNKNOWN_NO_DATA"
    elif externally_driven_seconds > raw_run_seconds:
        status = "DURATION_INCONSISTENT"
    else:
        status = "DURATIONS_DECLARED_NOT_VERIFIED"
    return {"raw_run_seconds": raw_run_seconds, "externally_driven_seconds": externally_driven_seconds,
            "declarations": declarations, "status": status, "adjusted_duration": None,
            "adjustment_computed": False, **_no_authority()}


def describe_engineering_equipment_target_declaration(*, target_class: str | None = None,
        matching_test_scope: bool | None = None) -> dict[str, Any]:
    """Preserve non-personal test target declarations without deriving attribution."""
    if target_class is not None and (type(target_class) is not str or target_class not in (
            "PRIMARY_COMPONENT", "SECONDARY_COMPONENT", "EXTERNAL_FIXTURE",
            "GENERAL_TEST", "AMBIGUOUS")):
        raise ValueError("unsupported equipment target class")
    declarations = _flags({"matching_test_scope": matching_test_scope})
    if matching_test_scope is False:
        status = "TARGET_SCOPE_BLOCKED"
    elif matching_test_scope is not True or target_class is None:
        status = "UNKNOWN_NO_DATA"
    elif target_class == "AMBIGUOUS":
        status = "TARGET_UNRESOLVED"
    else:
        status = "TARGET_DECLARED_NOT_VERIFIED"
    return {"target_class": target_class, "declarations": declarations, "status": status,
            "target_inferred": False, "target_assigned": False, **_no_authority()}


def describe_engineering_technical_evidence_type_separation(*,
        documentation_available: bool | None = None, measurement_reported: bool | None = None,
        replication_reported: bool | None = None,
        matching_test_scope: bool | None = None) -> dict[str, Any]:
    """Keep distinct non-personal test evidence declarations, without weighting."""
    declarations = _flags({"documentation_available": documentation_available,
                           "measurement_reported": measurement_reported,
                           "replication_reported": replication_reported,
                           "matching_test_scope": matching_test_scope})
    if matching_test_scope is False:
        status = "EVIDENCE_SCOPE_BLOCKED"
    elif matching_test_scope is not True or any(v is None for v in (
            documentation_available, measurement_reported, replication_reported)):
        status = "UNKNOWN_NO_DATA"
    else:
        status = "EVIDENCE_DECLARATIONS_NOT_VERIFIED"
    return {"declarations": declarations, "status": status, "evidence_weight": None,
            "weight_computed": False, "evidence_promoted": False, **_no_authority()}


def describe_engineering_equipment_transient_setpoint_separation(*,
        transient_reading: int | None = None, configured_setpoint: int | None = None,
        matching_units: bool | None = None, matching_test_scope: bool | None = None) -> dict[str, Any]:
    """Retain declared equipment transient and setpoint as independent values."""
    if any(v is not None and (type(v) is not int or v < 0) for v in (
            transient_reading, configured_setpoint)):
        raise ValueError("readings must be nonnegative integers or unknown")
    declarations = _flags({"matching_units": matching_units, "matching_test_scope": matching_test_scope})
    if matching_units is False or matching_test_scope is False:
        status = "READING_SCOPE_BLOCKED"
    elif (matching_units is not True or matching_test_scope is not True
            or transient_reading is None or configured_setpoint is None):
        status = "UNKNOWN_NO_DATA"
    else:
        status = "READINGS_DECLARED_NOT_VERIFIED"
    return {"transient_reading": transient_reading, "configured_setpoint": configured_setpoint,
            "declarations": declarations, "status": status, "setpoint_changed": False,
            "safety_clearance_granted": False, **_no_authority()}


def describe_engineering_equipment_capability_mode_separation(*,
        mode_supported: bool | None = None, mode_selected: bool | None = None,
        matching_test_scope: bool | None = None) -> dict[str, Any]:
    """Keep equipment mode support and mode selection declarations separate."""
    declarations = _flags({"mode_supported": mode_supported, "mode_selected": mode_selected,
                           "matching_test_scope": matching_test_scope})
    if matching_test_scope is False:
        status = "MODE_SCOPE_BLOCKED"
    elif matching_test_scope is not True or mode_supported is None or mode_selected is None:
        status = "UNKNOWN_NO_DATA"
    elif mode_supported is False and mode_selected is True:
        status = "MODE_DECLARATIONS_INCONSISTENT"
    else:
        status = "MODE_DECLARATIONS_NOT_VERIFIED"
    return {"declarations": declarations, "status": status, "mode_selection_inferred": False,
            "mode_activated": False, **_no_authority()}


def describe_engineering_equipment_mode_installation_separation(*,
        temporary_test_mode_selected: bool | None = None,
        permanent_configuration_reported: bool | None = None,
        matching_test_scope: bool | None = None) -> dict[str, Any]:
    """Separate temporary equipment test mode from reported permanent configuration."""
    declarations = _flags({"temporary_test_mode_selected": temporary_test_mode_selected,
                           "permanent_configuration_reported": permanent_configuration_reported,
                           "matching_test_scope": matching_test_scope})
    if matching_test_scope is False:
        status = "INSTALLATION_SCOPE_BLOCKED"
    elif (matching_test_scope is not True or temporary_test_mode_selected is None
            or permanent_configuration_reported is None):
        status = "UNKNOWN_NO_DATA"
    else:
        status = "INSTALLATION_DECLARATIONS_NOT_VERIFIED"
    return {"declarations": declarations, "status": status, "installation_inferred": False,
            "configuration_changed": False, **_no_authority()}


def describe_engineering_equipment_mode_authorization_separation(*,
        mode_selected: bool | None = None, test_authorization_reported: bool | None = None,
        matching_test_scope: bool | None = None) -> dict[str, Any]:
    """Keep synthetic equipment test mode and authorization declarations separate."""
    declarations = _flags({"mode_selected": mode_selected,
                           "test_authorization_reported": test_authorization_reported,
                           "matching_test_scope": matching_test_scope})
    if matching_test_scope is False or test_authorization_reported is False:
        status = "AUTHORIZATION_SCOPE_BLOCKED"
    elif matching_test_scope is not True or mode_selected is None or test_authorization_reported is None:
        status = "UNKNOWN_NO_DATA"
    else:
        status = "AUTHORIZATION_DECLARATIONS_NOT_VERIFIED"
    return {"declarations": declarations, "status": status, "authorization_inferred": False,
            "authorization_issued": False, **_no_authority()}


def describe_engineering_equipment_mode_execution_separation(*,
        mode_selected: bool | None = None, mode_execution_reported: bool | None = None,
        matching_test_scope: bool | None = None) -> dict[str, Any]:
    """Keep equipment mode selection and execution reports independent."""
    declarations = _flags({"mode_selected": mode_selected,
                           "mode_execution_reported": mode_execution_reported,
                           "matching_test_scope": matching_test_scope})
    if matching_test_scope is False:
        status = "EXECUTION_SCOPE_BLOCKED"
    elif matching_test_scope is not True or mode_selected is None or mode_execution_reported is None:
        status = "UNKNOWN_NO_DATA"
    else:
        status = "EXECUTION_DECLARATIONS_NOT_VERIFIED"
    return {"declarations": declarations, "status": status, "execution_inferred": False,
            "selection_inferred": False, "command_issued": False, **_no_authority()}


def describe_engineering_technical_scenario_label(*, scenario_label: str | None = None,
        matching_test_scope: bool | None = None) -> dict[str, Any]:
    """Preserve a declared synthetic technical scenario label without classification."""
    if scenario_label is not None and (type(scenario_label) is not str or scenario_label not in (
            "DEMONSTRATION_REPORTED", "WITHIN_DECLARED_RANGE", "UNCONFIRMED",
            "OUTSIDE_EVIDENCE", "GATE_BLOCKED", "AUTHORIZATION_UNRESOLVED",
            "CONFIGURATION_UNRESOLVED")):
        raise ValueError("unsupported technical scenario label")
    declarations = _flags({"matching_test_scope": matching_test_scope})
    if matching_test_scope is False or scenario_label == "GATE_BLOCKED":
        status = "SCENARIO_BLOCKED"
    elif matching_test_scope is not True or scenario_label is None:
        status = "UNKNOWN_NO_DATA"
    elif scenario_label in ("UNCONFIRMED", "AUTHORIZATION_UNRESOLVED", "CONFIGURATION_UNRESOLVED"):
        status = "SCENARIO_UNRESOLVED"
    else:
        status = "SCENARIO_LABEL_NOT_VERIFIED"
    return {"scenario_label": scenario_label, "declarations": declarations, "status": status,
            "classification_computed": False, "probability": None,
            "safety_clearance_granted": False, **_no_authority()}


def describe_engineering_technical_branch_outcome_label(*, outcome_label: str | None = None,
        test_authorization_reported: bool | None = None,
        matching_test_scope: bool | None = None) -> dict[str, Any]:
    """Preserve a declared non-personal test outcome label, never execute a branch."""
    if outcome_label is not None and (type(outcome_label) is not str or outcome_label not in (
            "UNRESOLVED", "REJECTED", "REDIRECTED", "ACKNOWLEDGED",
            "CONTINUED", "RESTARTED", "STOPPED", "EXECUTION_REPORTED")):
        raise ValueError("unsupported technical outcome label")
    declarations = _flags({"test_authorization_reported": test_authorization_reported,
                           "matching_test_scope": matching_test_scope})
    if matching_test_scope is False or test_authorization_reported is False:
        status = "OUTCOME_SCOPE_BLOCKED"
    elif matching_test_scope is not True or outcome_label is None:
        status = "UNKNOWN_NO_DATA"
    elif outcome_label == "UNRESOLVED":
        status = "OUTCOME_UNRESOLVED"
    elif outcome_label == "EXECUTION_REPORTED" and test_authorization_reported is not True:
        status = "OUTCOME_AUTHORIZATION_UNRESOLVED"
    else:
        status = "OUTCOME_LABEL_NOT_VERIFIED"
    return {"outcome_label": outcome_label, "declarations": declarations, "status": status,
            "branch_simulated": False, "branch_executed": False, **_no_authority()}


def describe_engineering_technical_evidence_bound_separation(*,
        declared_upper_bound: int | None = None, configured_target: int | None = None,
        matching_units: bool | None = None, matching_test_scope: bool | None = None) -> dict[str, Any]:
    """Retain a technical evidence-bound declaration separately from a configured target."""
    if any(v is not None and (type(v) is not int or v < 0) for v in (
            declared_upper_bound, configured_target)):
        raise ValueError("bound and target must be nonnegative integers or unknown")
    declarations = _flags({"matching_units": matching_units, "matching_test_scope": matching_test_scope})
    if matching_units is False or matching_test_scope is False:
        status = "BOUND_SCOPE_BLOCKED"
    elif matching_units is not True or matching_test_scope is not True or declared_upper_bound is None:
        status = "UNKNOWN_NO_DATA"
    else:
        status = "BOUND_DECLARED_NOT_VERIFIED"
    return {"declared_upper_bound": declared_upper_bound, "configured_target": configured_target,
            "declarations": declarations, "status": status, "target_inferred": False,
            "bound_computed": False, "target_changed": False, **_no_authority()}


def describe_engineering_technical_test_class_separation(*, test_class: str | None = None,
        severity: int | None = None, execution_authorized: bool | None = None,
        scope_matches: bool | None = None) -> dict[str, Any]:
    """Keep a synthetic software test class separate from severity and authorization."""
    if test_class is not None and (type(test_class) is not str or test_class not in ("UNIT", "INTEGRATION", "SYSTEM", "STRESS")):
        raise ValueError("unknown technical test class")
    if severity is not None and (type(severity) is not int or severity < 0):
        raise ValueError("severity must be a nonnegative integer or unknown")
    declarations = _flags({"execution_authorized": execution_authorized, "scope_matches": scope_matches})
    if scope_matches is False:
        status = "TEST_SCOPE_BLOCKED"
    elif scope_matches is not True or test_class is None:
        status = "UNKNOWN_NO_DATA"
    else:
        status = "TEST_CLASS_DECLARED_NOT_VERIFIED"
    return {"test_class": test_class, "severity": severity, "declarations": declarations,
            "status": status, "severity_inferred": False, "progression_inferred": False,
            "test_executed": False, **_no_authority()}


def describe_engineering_technical_independent_baseline(*, reference_baseline: str | None = None, branch_baseline: str | None = None, prior_output_used: bool | None = None) -> dict[str, Any]:
    """Checks whether explicitly supplied synthetic software test baseline labels match, and rejects declared carryover between independent tests."""
    allowed = ("BASELINE_A", "BASELINE_B", "BASELINE_C")
    if any(v is not None and (type(v) is not str or v not in allowed)
           for v in (reference_baseline, branch_baseline)):
        raise ValueError("unknown synthetic baseline label")
    declarations = _flags({"prior_output_used": prior_output_used})
    if prior_output_used is True or (reference_baseline is not None and branch_baseline is not None
                                     and reference_baseline != branch_baseline):
        status = "INDEPENDENT_BASELINE_BLOCKED"
    elif reference_baseline is None or branch_baseline is None or prior_output_used is not False:
        status = "UNKNOWN_NO_DATA"
    else:
        status = "BASELINE_MATCH_DECLARED_NOT_VERIFIED"
    return {"reference_baseline": reference_baseline, "branch_baseline": branch_baseline,
            "declarations": declarations, "status": status, "baseline_generated": False,
            "baseline_changed": False, "test_simulated": False, **_no_authority()}


def describe_engineering_technical_counterfactual_chain_label(*, sequential: bool | None = None, chain_label: str | None = None, observed_history: bool | None = None) -> dict[str, Any]:
    """Requires an explicit COUNTERFACTUAL CHAIN label for declared sequential synthetic software test scenarios, rejects observed-history labeling, and preserves missing declarations."""
    if chain_label is not None and (type(chain_label) is not str or
                                    chain_label not in ("COUNTERFACTUAL CHAIN", "INDEPENDENT")):
        raise ValueError("unknown synthetic test label")
    declarations = _flags({"sequential": sequential, "observed_history": observed_history})
    if observed_history is True or (sequential is True and chain_label == "INDEPENDENT") or (
            sequential is False and chain_label == "COUNTERFACTUAL CHAIN"):
        status = "TEST_LABEL_BLOCKED"
    elif sequential is None or chain_label is None or observed_history is not False:
        status = "UNKNOWN_NO_DATA"
    else:
        status = "TEST_LABEL_DECLARED_NOT_VERIFIED"
    return {"chain_label": chain_label, "declarations": declarations, "status": status,
            "chain_generated": False, "test_simulated": False, "history_recorded": False,
            **_no_authority()}


def describe_engineering_technical_trigger_controller_separation(*, trigger_component: str | None = None, controller_component: str | None = None, scope_matches: bool | None = None) -> dict[str, Any]:
    """Preserves separately declared synthetic software test trigger and controller component roles."""
    allowed = ("TEST_HARNESS", "SCHEDULER", "FIXTURE", "MOCK_SERVICE")
    if any(v is not None and (type(v) is not str or v not in allowed)
           for v in (trigger_component, controller_component)):
        raise ValueError("unknown synthetic component role")
    declarations = _flags({"scope_matches": scope_matches})
    if scope_matches is False:
        status = "ROLE_SCOPE_BLOCKED"
    elif scope_matches is not True or trigger_component is None or controller_component is None:
        status = "UNKNOWN_NO_DATA"
    else:
        status = "ROLES_DECLARED_NOT_VERIFIED"
    return {"trigger_component": trigger_component, "controller_component": controller_component,
            "declarations": declarations, "status": status, "trigger_inferred": False,
            "controller_inferred": False, "telemetry_persisted": False, **_no_authority()}


def describe_engineering_technical_independent_trigger_evidence(*, independent_trigger_record: bool | None = None, harness_response_only: bool | None = None, scope_matches: bool | None = None) -> dict[str, Any]:
    """Separates a declared independent synthetic software test trigger record from an ordinary response to a test harness."""
    declarations = _flags({"independent_trigger_record": independent_trigger_record,
                           "harness_response_only": harness_response_only, "scope_matches": scope_matches})
    if scope_matches is False or harness_response_only is True:
        status = "INDEPENDENT_TRIGGER_UNSUPPORTED"
    elif independent_trigger_record is False:
        status = "INDEPENDENT_TRIGGER_UNSUPPORTED"
    elif (scope_matches is not True or independent_trigger_record is not True or
          harness_response_only is not False):
        status = "UNKNOWN_NO_DATA"
    else:
        status = "TRIGGER_RECORD_DECLARED_NOT_VERIFIED"
    return {"declarations": declarations, "status": status,
            "trigger_inferred": False, "record_verified": False, "test_executed": False,
            **_no_authority()}


def describe_engineering_technical_control_fixture_separation(*, fixture_category: str | None = None, target_system_test: bool | None = None, scope_matches: bool | None = None) -> dict[str, Any]:
    """Preserves an explicit synthetic software control fixture category separately from a target-system test declaration, rejecting conflicting scope without inferring target behavior or computing calibration."""
    if fixture_category is not None and (type(fixture_category) is not str or fixture_category not in (
            "MOCK", "NEGATIVE_CONTROL", "REFERENCE", "HYPOTHETICAL")):
        raise ValueError("unknown technical control fixture category")
    declarations = _flags({"target_system_test": target_system_test, "scope_matches": scope_matches})
    if scope_matches is False or (fixture_category is not None and target_system_test is True):
        status = "CONTROL_SCOPE_BLOCKED"
    elif fixture_category is None or target_system_test is not False or scope_matches is not True:
        status = "UNKNOWN_NO_DATA"
    else:
        status = "CONTROL_FIXTURE_DECLARED_NOT_VERIFIED"
    return {"fixture_category": fixture_category, "declarations": declarations, "status": status,
            "target_behavior_inferred": False, "calibration_computed": False,
            "test_executed": False, **_no_authority()}


def describe_engineering_technical_counterfactual_motion_availability(*, hypothetical_only: bool | None = None, chronological_replay: bool | None = None, ordered_samples_declared: bool | None = None) -> dict[str, Any]:
    """Marks synthetic hypothetical test motion metrics not applicable and distinguishes a declared chronological instrument replay from missing or conflicting provenance; does not compute velocity or acceleration."""
    declarations = _flags({"hypothetical_only": hypothetical_only,
                           "chronological_replay": chronological_replay,
                           "ordered_samples_declared": ordered_samples_declared})
    if (hypothetical_only is True and chronological_replay is True) or (
            chronological_replay is True and ordered_samples_declared is False):
        status = "MOTION_PROVENANCE_BLOCKED"
    elif hypothetical_only is True and chronological_replay is False:
        status = "N/A — COUNTERFACTUAL"
    elif hypothetical_only is False and chronological_replay is True and ordered_samples_declared is True:
        status = "REPLAY_DECLARED_NOT_VERIFIED"
    else:
        status = "UNKNOWN_NO_DATA"
    return {"declarations": declarations, "status": status, "velocity": None,
            "acceleration": None, "motion_computed": False, "replay_executed": False,
            **_no_authority()}


def describe_engineering_technical_modifier_selection_separation(*, modifier_improved: bool | None = None, mode_selected: bool | None = None, scope_matches: bool | None = None) -> dict[str, Any]:
    """Retains a declared technical reliability or safety improvement independently from a configured equipment operating-mode selection, without selecting or changing any mode."""
    declarations = _flags({"modifier_improved": modifier_improved, "mode_selected": mode_selected,
                           "scope_matches": scope_matches})
    if scope_matches is False:
        status = "SELECTION_SCOPE_BLOCKED"
    elif scope_matches is not True or modifier_improved is None or mode_selected is None:
        status = "UNKNOWN_NO_DATA"
    else:
        status = "INDEPENDENT_DECLARATIONS_NOT_VERIFIED"
    return {"declarations": declarations, "status": status, "selection_inferred": False,
            "selection_installed": False, "mode_changed": False, **_no_authority()}


def describe_engineering_technical_blocker_authorization_separation(*, interlock_cleared: bool | None = None, authorization_declared: bool | None = None, scope_matches: bool | None = None) -> dict[str, Any]:
    """Retains a declared technical interlock clearance independently from a separately declared test authorization. An active interlock blocks the declaration, and its clearance never grants authorization or executes an operation."""
    declarations = _flags({"interlock_cleared": interlock_cleared,
                           "authorization_declared": authorization_declared, "scope_matches": scope_matches})
    if scope_matches is False or interlock_cleared is False or authorization_declared is False:
        status = "TECHNICAL_AUTHORIZATION_BLOCKED"
    elif scope_matches is not True or interlock_cleared is not True or authorization_declared is not True:
        status = "UNKNOWN_NO_DATA"
    else:
        status = "SEPARATE_AUTHORIZATION_DECLARED_NOT_VERIFIED"
    return {"declarations": declarations, "status": status, "authorization_inferred": False,
            "interlock_changed": False, "operation_executed": False, **_no_authority()}


def describe_engineering_technical_conditional_restriction_separation(*, restricted_condition_present: bool | None = None, conditional_prohibition_declared: bool | None = None, authorization_declared: bool | None = None, scope_matches: bool | None = None) -> dict[str, Any]:
    """Separates a declared condition-specific software operation restriction from an independent authorization declaration. The absence of the restricted condition cannot establish authorization; unknown condition applicability remains unresolved."""
    declarations = _flags({"restricted_condition_present": restricted_condition_present,
                           "conditional_prohibition_declared": conditional_prohibition_declared,
                           "authorization_declared": authorization_declared, "scope_matches": scope_matches})
    if scope_matches is False or authorization_declared is False or (
            restricted_condition_present is True and conditional_prohibition_declared is True):
        status = "CONDITIONAL_RESTRICTION_BLOCKED"
    elif (scope_matches is not True or restricted_condition_present is None or
          conditional_prohibition_declared is None or authorization_declared is not True):
        status = "UNKNOWN_NO_DATA"
    else:
        status = "AUTHORIZATION_DECLARED_NOT_VERIFIED"
    return {"declarations": declarations, "status": status, "inverse_permission_inferred": False,
            "restriction_changed": False, "operation_executed": False, **_no_authority()}


def describe_engineering_technical_capability_authorization_separation(*, capability_demonstrated: bool | None = None, authorization_declared: bool | None = None, scope_matches: bool | None = None) -> dict[str, Any]:
    """Keeps a declared synthetic equipment operation capability separate from an independently declared operation authorization; demonstrated capability cannot authorize an operation."""
    declarations = _flags({"capability_demonstrated": capability_demonstrated,
                           "authorization_declared": authorization_declared, "scope_matches": scope_matches})
    if scope_matches is False or authorization_declared is False or capability_demonstrated is False:
        status = "CAPABILITY_OR_AUTHORIZATION_BLOCKED"
    elif scope_matches is not True or capability_demonstrated is not True or authorization_declared is not True:
        status = "UNKNOWN_NO_DATA"
    else:
        status = "SEPARATE_DECLARATIONS_NOT_VERIFIED"
    return {"declarations": declarations, "status": status, "authorization_inferred": False,
            "capability_inferred": False, "operation_executed": False, **_no_authority()}


def describe_engineering_technical_sandbox_context_assumptions(*, isolated: bool | None = None, no_live_dependencies: bool | None = None, stoppable: bool | None = None, context_changed: bool | None = None) -> dict[str, Any]:
    """Reports a default isolated software test fixture profile as assumptions only, preserving unknown and adverse declared conditions without assuming actual environmental safety or authorizing execution."""
    declarations = _flags({"isolated": isolated, "no_live_dependencies": no_live_dependencies,
                           "stoppable": stoppable, "context_changed": context_changed})
    if any(v is False for v in (isolated, no_live_dependencies, stoppable)):
        status = "SANDBOX_CONTEXT_BLOCKED"
    elif context_changed is True:
        status = "FRESH_CONTEXT_REVIEW_REQUIRED"
    elif all(v is True for v in (isolated, no_live_dependencies, stoppable)) and context_changed is False:
        status = "CONTEXT_DECLARED_NOT_VERIFIED"
    else:
        status = "UNKNOWN_NO_DATA"
    return {"default_fixture_assumptions": ("ISOLATED", "NO_LIVE_DEPENDENCIES", "STOPPABLE"),
            "declarations": declarations, "status": status, "actual_safety_verified": False,
            "assumptions_promoted": False, "test_executed": False, **_no_authority()}


def describe_engineering_technical_fresh_operation_authorization(*, prior_authorization: bool | None = None, current_authorization: bool | None = None, current_scope_matches: bool | None = None) -> dict[str, Any]:
    """Preserves prior and current operation authorization declarations separately for synthetic software tests; a previous declaration cannot fill a missing or denied current declaration."""
    declarations = _flags({"prior_authorization": prior_authorization,
                           "current_authorization": current_authorization,
                           "current_scope_matches": current_scope_matches})
    if current_authorization is False or current_scope_matches is False:
        status = "CURRENT_OPERATION_BLOCKED"
    elif current_authorization is not True or current_scope_matches is not True:
        status = "UNKNOWN_NO_DATA"
    else:
        status = "CURRENT_AUTHORIZATION_DECLARED_NOT_VERIFIED"
    return {"declarations": declarations, "status": status, "prior_authorization_carried": False,
            "current_authorization_inferred": False, "operation_executed": False, **_no_authority()}


def describe_engineering_technical_no_automatic_test_progression(*, sequential_requested: bool | None = None, prior_step_output_used: bool | None = None, scope_matches: bool | None = None) -> dict[str, Any]:
    """Reports an independent synthetic software test mode as the default and distinguishes explicitly requested sequential tests from unauthorized or unresolved chaining; no higher-load step is inferred, scheduled or executed."""
    declarations = _flags({"sequential_requested": sequential_requested,
                           "prior_step_output_used": prior_step_output_used, "scope_matches": scope_matches})
    if scope_matches is False or (sequential_requested is False and prior_step_output_used is True):
        status = "TEST_PROGRESSION_BLOCKED"
    elif scope_matches is not True or sequential_requested is None or prior_step_output_used is None:
        status = "UNKNOWN_NO_DATA"
    elif sequential_requested is True:
        status = "SEQUENTIAL_TEST_DECLARED_NOT_VERIFIED"
    else:
        status = "INDEPENDENT_TEST_DECLARED_NOT_VERIFIED"
    return {"default_mode": "INDEPENDENT", "declarations": declarations, "status": status,
            "next_step_inferred": False, "next_step_scheduled": False, "test_executed": False,
            **_no_authority()}


def describe_engineering_technical_model_frequency_separation(*, matching_draws: int | None = None, total_draws: int | None = None, model_only_declared: bool | None = None, real_world_probability_claimed: bool | None = None) -> dict[str, Any]:
    """Keeps declared synthetic software model draw counts and their fraction explicitly labeled as model-only; rejects attempted real-world probability labeling and does not estimate real-world outcomes or run a simulation."""
    if matching_draws is not None and (type(matching_draws) is not int or matching_draws < 0):
        raise ValueError("matching draws must be a nonnegative integer or unknown")
    if total_draws is not None and (type(total_draws) is not int or total_draws <= 0):
        raise ValueError("total draws must be a positive integer or unknown")
    if matching_draws is not None and total_draws is not None and matching_draws > total_draws:
        raise ValueError("matching draws cannot exceed total draws")
    declarations = _flags({"model_only_declared": model_only_declared,
                           "real_world_probability_claimed": real_world_probability_claimed})
    fraction = None
    if model_only_declared is False or real_world_probability_claimed is True:
        status = "MODEL_FREQUENCY_LABEL_BLOCKED"
    elif (model_only_declared is not True or real_world_probability_claimed is not False or
          matching_draws is None or total_draws is None):
        status = "UNKNOWN_NO_DATA"
    else:
        status = "MODEL_FREQUENCY_FROM_DECLARED_COUNTS"
        fraction = matching_draws / total_draws
    return {"matching_draws": matching_draws, "total_draws": total_draws, "declarations": declarations,
            "status": status, "model_draw_fraction": fraction, "real_world_probability": None,
            "real_world_probability_inferred": False, "draws_verified": False,
            "simulation_executed": False, **_no_authority()}


def describe_engineering_technical_run_invalidation_matrix(*, baseline_valid: bool | None = None, timeline_valid: bool | None = None, schema_valid: bool | None = None, calibration_valid: bool | None = None, gates_valid: bool | None = None, provenance_valid: bool | None = None, sample_count_valid: bool | None = None, source_immutable: bool | None = None) -> dict[str, Any]:
    """Reports an explicit synthetic software test prerequisite matrix; any failed invariant blocks the whole declaration and missing prerequisites remain unresolved. No simulation or execution is performed."""
    declarations = _flags({"baseline_valid": baseline_valid, "timeline_valid": timeline_valid, "schema_valid": schema_valid, "calibration_valid": calibration_valid, "gates_valid": gates_valid, "provenance_valid": provenance_valid, "sample_count_valid": sample_count_valid, "source_immutable": source_immutable})
    if "DECLARED_ABSENT" in declarations.values():
        status = "RUN_DECLARATION_INVALID"
    elif "UNKNOWN_NO_DATA" in declarations.values():
        status = "UNKNOWN_NO_DATA"
    else:
        status = "RUN_PREREQUISITES_DECLARED_NOT_VERIFIED"
    return {"declarations": declarations, "status": status, "failed_invariants": tuple(k for k, v in declarations.items() if v == "DECLARED_ABSENT"), "missing_invariants": tuple(k for k, v in declarations.items() if v == "UNKNOWN_NO_DATA"), "test_executed": False, **_no_authority()}


def describe_engineering_technical_packet_replay_declarations(*, chronological: bool | None = None, input_immutable: bool | None = None, baseline_bound: bool | None = None, decoder_declared: bool | None = None, observed_derived_separated: bool | None = None) -> dict[str, Any]:
    """Checks explicit synthetic instrument-log replay declarations for chronology, immutable input, bounded baseline, decoder identity and observed-versus-derived separation. Does not replay or classify personal events."""
    declarations = _flags({"chronological": chronological, "input_immutable": input_immutable, "baseline_bound": baseline_bound, "decoder_declared": decoder_declared, "observed_derived_separated": observed_derived_separated})
    if "DECLARED_ABSENT" in declarations.values():
        status = "TECHNICAL_REPLAY_BLOCKED"
    elif "UNKNOWN_NO_DATA" in declarations.values():
        status = "UNKNOWN_NO_DATA"
    else:
        status = "TECHNICAL_REPLAY_DECLARED_NOT_VERIFIED"
    return {"declarations": declarations, "status": status, "mode": "INSTRUMENT_LOG_REPLAY", "replay_executed": False, "test_executed": False, **_no_authority()}


def describe_engineering_technical_pure_counterfactual_declarations(*, hypothetical_declared: bool | None = None, baseline_frozen: bool | None = None, sandbox_isolated: bool | None = None, model_only_label: bool | None = None, no_observation_claim: bool | None = None, no_evidence_promotion: bool | None = None) -> dict[str, Any]:
    """Checks an explicitly hypothetical synthetic software fixture with a frozen baseline, isolation and model-only labeling. Rejects historical or evidence promotion claims; no simulation is performed."""
    declarations = _flags({"hypothetical_declared": hypothetical_declared, "baseline_frozen": baseline_frozen, "sandbox_isolated": sandbox_isolated, "model_only_label": model_only_label, "no_observation_claim": no_observation_claim, "no_evidence_promotion": no_evidence_promotion})
    if "DECLARED_ABSENT" in declarations.values():
        status = "COUNTERFACTUAL_FIXTURE_BLOCKED"
    elif "UNKNOWN_NO_DATA" in declarations.values():
        status = "UNKNOWN_NO_DATA"
    else:
        status = "COUNTERFACTUAL_FIXTURE_DECLARED_NOT_VERIFIED"
    return {"declarations": declarations, "status": status, "mode": "COUNTERFACTUAL / MODEL TEST — NOT OBSERVATION", "simulation_executed": False, "test_executed": False, **_no_authority()}


def describe_engineering_technical_sequential_counterfactual_declarations(*, explicit_chain_request: bool | None = None, conditional_chain_label: bool | None = None, assumptions_documented: bool | None = None, sandbox_isolated: bool | None = None, gates_respected: bool | None = None, no_history_promotion: bool | None = None) -> dict[str, Any]:
    """Checks explicitly requested sequential synthetic software test declarations for conditional-chain labeling, assumed transition documentation, isolation, gate compliance and no historical promotion. Does not generate or execute a chain."""
    declarations = _flags({"explicit_chain_request": explicit_chain_request, "conditional_chain_label": conditional_chain_label, "assumptions_documented": assumptions_documented, "sandbox_isolated": sandbox_isolated, "gates_respected": gates_respected, "no_history_promotion": no_history_promotion})
    if "DECLARED_ABSENT" in declarations.values():
        status = "CONDITIONAL_CHAIN_BLOCKED"
    elif "UNKNOWN_NO_DATA" in declarations.values():
        status = "UNKNOWN_NO_DATA"
    else:
        status = "CONDITIONAL_CHAIN_DECLARED_NOT_VERIFIED"
    return {"declarations": declarations, "status": status, "mode": "COUNTERFACTUAL CHAIN", "simulation_executed": False, "chain_generated": False, "test_executed": False, **_no_authority()}


def describe_engineering_technical_protocol_recompile_declarations(*, tracking_changed: bool | None = None, display_changed: bool | None = None, axis_changed: bool | None = None, dependency_changed: bool | None = None, new_plane: bool | None = None, redesign_requested: bool | None = None, documentation_changed: bool | None = None, ordinary_data_changed: bool | None = None) -> dict[str, Any]:
    """Classifies explicit synthetic software protocol changes separately from ordinary incoming data. Architecture, tracking, display, dependency, or explicit redesign declarations require version review; documentation-only changes require patch review. No compilation or version mutation occurs."""
    declarations = _flags({"tracking_changed": tracking_changed, "display_changed": display_changed, "axis_changed": axis_changed, "dependency_changed": dependency_changed, "new_plane": new_plane, "redesign_requested": redesign_requested, "documentation_changed": documentation_changed, "ordinary_data_changed": ordinary_data_changed})
    structural = (tracking_changed, display_changed, axis_changed, dependency_changed, new_plane, redesign_requested)
    if any(v is True for v in structural):
        status = "PROTOCOL_VERSION_REVIEW_REQUIRED"
    elif any(v is None for v in structural) or documentation_changed is None:
        status = "UNKNOWN_NO_DATA"
    elif documentation_changed is True:
        status = "DOCUMENTATION_PATCH_REVIEW_REQUIRED"
    else:
        status = "NO_PROTOCOL_RECOMPILE_DECLARED"
    return {"declarations": declarations, "status": status, "compiled": False,
            "version_changed": False, "test_executed": False, **_no_authority()}


def describe_engineering_technical_packet_refresh_version_separation(*, new_packet: bool | None = None, architecture_changed: bool | None = None, documentation_changed: bool | None = None) -> dict[str, Any]:
    """Separates a new synthetic instrument-data packet from declared protocol architecture or documentation changes. Data-only refresh never requires recompilation or a version change; unknown change classification remains unresolved."""
    declarations = _flags({"new_packet": new_packet, "architecture_changed": architecture_changed, "documentation_changed": documentation_changed})
    if architecture_changed is True:
        status = "PROTOCOL_VERSION_REVIEW_REQUIRED"
    elif architecture_changed is None or documentation_changed is None:
        status = "UNKNOWN_NO_DATA"
    elif documentation_changed is True:
        status = "DOCUMENTATION_PATCH_REVIEW_REQUIRED"
    elif new_packet is True:
        status = "INPUT_REFRESH_ONLY"
    elif new_packet is False:
        status = "NO_CHANGE_DECLARED"
    else:
        status = "UNKNOWN_NO_DATA"
    return {"declarations": declarations, "status": status, "compiled": False,
            "version_changed": False, "inputs_refreshed": False, **_no_authority()}


def describe_engineering_technical_invocation_prerequisite_declarations(*, request_declared: bool | None = None, dependencies_resolved: bool | None = None, seed_declared: bool | None = None, sample_count_declared: bool | None = None, input_horizon_frozen: bool | None = None, calibration_declared: bool | None = None, sandbox_isolated: bool | None = None, mode_declared: bool | None = None, diagnostics_declared: bool | None = None, source_immutable: bool | None = None) -> dict[str, Any]:
    """Checks explicit synthetic software test invocation declarations for request, dependency resolution, seed and sample-count configuration, input horizon, calibration, sandbox, mode, diagnostics and source immutability. No command is registered, invoked or executed."""
    declarations = _flags({"request_declared": request_declared, "dependencies_resolved": dependencies_resolved, "seed_declared": seed_declared, "sample_count_declared": sample_count_declared, "input_horizon_frozen": input_horizon_frozen, "calibration_declared": calibration_declared, "sandbox_isolated": sandbox_isolated, "mode_declared": mode_declared, "diagnostics_declared": diagnostics_declared, "source_immutable": source_immutable})
    if "DECLARED_ABSENT" in declarations.values():
        status = "INVOCATION_DECLARATION_BLOCKED"
    elif "UNKNOWN_NO_DATA" in declarations.values():
        status = "UNKNOWN_NO_DATA"
    else:
        status = "INVOCATION_PREREQUISITES_DECLARED_NOT_VERIFIED"
    return {"declarations": declarations, "status": status,
            "missing": tuple(k for k, v in declarations.items() if v == "UNKNOWN_NO_DATA"),
            "failed": tuple(k for k, v in declarations.items() if v == "DECLARED_ABSENT"),
            "command_registered": False, "command_invoked": False, "test_executed": False,
            **_no_authority()}


def describe_engineering_technical_daily_series_separation(*, observed_status: str | None = None, estimated_status: str | None = None, observed_provenance: bool | None = None, estimated_provenance: bool | None = None, estimated_confidence: bool | None = None, estimate_promoted: bool | None = None) -> dict[str, Any]:
    """Separates explicitly declared synthetic instrument observations and estimates into independent daily-series status labels, requiring declared provenance and confidence for populated estimates. Rejects promotion of an estimate to observed evidence. No rows are stored or values estimated."""
    observed = ("DIRECT_OBSERVED", "DERIVED_FROM_DIRECT", "NO_NEW_PACKET", "UNRESOLVED")
    estimated = ("DIRECT_OBSERVED", "DERIVED_FROM_DIRECT", "FILTERED_CARRY", "MODEL_ESTIMATED", "BOUNDARY_PINNED", "UNRESOLVED")
    if observed_status is not None and (type(observed_status) is not str or observed_status not in observed):
        raise ValueError("unknown observed-series status")
    if estimated_status is not None and (type(estimated_status) is not str or estimated_status not in estimated):
        raise ValueError("unknown estimated-series status")
    declarations = _flags({"observed_provenance": observed_provenance,
                           "estimated_provenance": estimated_provenance,
                           "estimated_confidence": estimated_confidence,
                           "estimate_promoted": estimate_promoted})
    required = []
    if observed_status in ("DIRECT_OBSERVED", "DERIVED_FROM_DIRECT"):
        required.append(observed_provenance)
    if estimated_status is not None and estimated_status != "UNRESOLVED":
        required.extend((estimated_provenance, estimated_confidence))
    # An estimated row cannot fill a missing observed row.
    if estimate_promoted is True or any(v is False for v in required):
        status = "DAILY_SERIES_DECLARATION_BLOCKED"
    elif (observed_status is None or estimated_status is None or
          "UNRESOLVED" in (observed_status, estimated_status) or
          estimate_promoted is not False or any(v is None for v in required)):
        status = "UNKNOWN_NO_DATA"
    else:
        status = "SEPARATE_DAILY_SERIES_DECLARED_NOT_VERIFIED"
    return {"observed_status": observed_status, "estimated_status": estimated_status,
            "declarations": declarations, "status": status,
            "estimate_promoted": False, "estimate_generated": False, "rows_written": False,
            **_no_authority()}


def describe_engineering_technical_daily_cutoff_validation(*, cutoff_day: str | None = None, record_day: str | None = None, available_day: str | None = None, retrospective: bool | None = None) -> dict[str, Any]:
    """Compares explicitly supplied synthetic instrument record and availability dates with a declared daily forecast cutoff. Later records or later availability block live use; retrospective labeling stays separate. Does not perform forecasting or access records."""
    from datetime import date

    def parse(value: str | None) -> date | None:
        if value is None:
            return None
        if type(value) is not str:
            raise ValueError("date must be ISO YYYY-MM-DD")
        result = date.fromisoformat(value)
        if result.isoformat() != value:
            raise ValueError("date must be ISO YYYY-MM-DD")
        return result

    cutoff, record, available = (parse(v) for v in (cutoff_day, record_day, available_day))
    declarations = _flags({"retrospective": retrospective})
    future_fields = tuple(k for k, v in (("record_day", record), ("available_day", available))
                          if cutoff is not None and v is not None and v > cutoff)
    live_eligible = False
    if record is not None and available is not None and available < record:
        status = "RECORD_CHRONOLOGY_BLOCKED"
    elif retrospective is False and future_fields:
        status = "LIVE_CUTOFF_BLOCKED"
    elif None in (cutoff, record, available) or retrospective is None:
        status = "UNKNOWN_NO_DATA"
    elif retrospective is True:
        status = "RETROSPECTIVE-SMOOTHED / NOT LIVE-CAUSAL"
    else:
        status = "CUTOFF_DECLARATION_WITHIN_HORIZON_NOT_VERIFIED"
        live_eligible = True
    return {"cutoff_day": cutoff_day, "record_day": record_day, "available_day": available_day,
            "declarations": declarations, "future_fields": future_fields, "status": status,
            "declared_live_cutoff_eligible": live_eligible, "forecast_generated": False,
            "record_accessed": False, **_no_authority()}


def describe_engineering_technical_daily_numeric_completeness(*, required_fields: tuple[str, ...] | None = None, numeric_values: dict[str, int | float | None] | None = None) -> dict[str, Any]:
    """Checks an explicitly configured synthetic instrument daily-row numeric schema for missing, nonnumeric, boolean or nonfinite required values. Reports missingness without inventing numbers, coercing categories, computing estimates or storing rows."""
    from math import isfinite

    if required_fields is not None:
        if (type(required_fields) is not tuple or not required_fields or
                any(type(k) is not str or not k.strip() or k != k.strip() for k in required_fields) or
                len(set(required_fields)) != len(required_fields)):
            raise ValueError("required fields must be a nonempty tuple of unique field names")
    if numeric_values is not None:
        if type(numeric_values) is not dict or any(type(k) is not str or not k.strip() or k != k.strip() for k in numeric_values):
            raise ValueError("numeric values must be a dictionary with explicit field names")
    missing = ()
    invalid = ()
    if required_fields is None or numeric_values is None:
        status = "UNKNOWN_NO_DATA"
    else:
        missing = tuple(k for k in required_fields if numeric_values.get(k) is None)
        invalid = tuple(k for k in required_fields if numeric_values.get(k) is not None and
                        (type(numeric_values[k]) not in (int, float) or
                         (type(numeric_values[k]) is float and not isfinite(numeric_values[k]))))
        status = "NUMERIC_COMPLETENESS_ERROR" if missing or invalid else "REQUIRED_NUMERICS_PRESENT_NOT_VERIFIED"
    return {"required_fields": required_fields, "missing_fields": missing,
            "invalid_fields": invalid, "status": status, "values_invented": False,
            "categories_coerced": False, "estimates_generated": False, "rows_written": False,
            **_no_authority()}


def describe_engineering_technical_missing_day_filter(*, packet_present: bool | None = None, prior_row_available: bool | None = None, causal_filter_declared: bool | None = None, estimate_labeled: bool | None = None, zero_assumed: bool | None = None) -> dict[str, Any]:
    """Classifies missing synthetic instrument packets separately from observed zero values; preserves missing-day rows and requires explicitly declared causal filter provenance before describing a carried estimate. Does not generate estimates."""
    declarations = _flags({"packet_present": packet_present, "prior_row_available": prior_row_available,
                           "causal_filter_declared": causal_filter_declared, "estimate_labeled": estimate_labeled,
                           "zero_assumed": zero_assumed})
    if packet_present is False and (zero_assumed is True or estimate_labeled is False):
        status = "MISSING_DAY_DECLARATION_BLOCKED"
    elif packet_present is True:
        status = "PACKET_PRESENT_NOT_VERIFIED"
    elif packet_present is False:
        if all(v is True for v in (prior_row_available, causal_filter_declared, estimate_labeled)) and zero_assumed is False:
            status = "FILTERED_CARRY_DECLARED_NOT_VERIFIED"
        else:
            status = "MISSING_DAY_UNRESOLVED"
    else:
        status = "UNKNOWN_NO_DATA"
    return {"status": status, "declarations": declarations, "row_required": True,
            "zero_imputed": False, "estimate_generated": False, "rows_written": False, **_no_authority()}


def describe_engineering_technical_daily_continuity_assertions(*, start_day: str | None = None, end_day: str | None = None, row_days: tuple[str, ...] | None = None, numeric_complete: bool | None = None, provenance_complete: bool | None = None, cutoff_valid: bool | None = None) -> dict[str, Any]:
    """Validates a declared synthetic instrument daily calendar sequence for exact inclusive endpoints, order, duplicate and missing days, plus explicit numeric completeness, provenance and cutoff checks. No ledger or forecast is produced."""
    from datetime import date
    def parse(v: str) -> date:
        if type(v) is not str:
            raise ValueError("day must be ISO YYYY-MM-DD")
        d = date.fromisoformat(v)
        if d.isoformat() != v:
            raise ValueError("day must be ISO YYYY-MM-DD")
        return d
    start = parse(start_day) if start_day is not None else None
    end = parse(end_day) if end_day is not None else None
    if row_days is not None and type(row_days) is not tuple:
        raise ValueError("row days must be a tuple")
    rows = tuple(parse(v) for v in row_days) if row_days is not None else None
    declarations = _flags({"numeric_complete": numeric_complete, "provenance_complete": provenance_complete,
                           "cutoff_valid": cutoff_valid})
    expected = (end - start).days + 1 if start is not None and end is not None else None
    issues = []
    if expected is not None and expected <= 0:
        issues.append("REVERSED_RANGE")
    if rows is not None:
        if len(set(rows)) != len(rows):
            issues.append("DUPLICATE_DAYS")
        if any((b-a).days != 1 for a,b in zip(rows, rows[1:])):
            issues.append("NONCONTIGUOUS_OR_UNORDERED")
        if expected is not None and len(rows) != expected:
            issues.append("ROW_COUNT_MISMATCH")
        if start is not None and (not rows or rows[0] != start):
            issues.append("START_MISMATCH")
        if end is not None and (not rows or rows[-1] != end):
            issues.append("END_MISMATCH")
    issues.extend(k for k,v in declarations.items() if v == "DECLARED_ABSENT")
    if issues:
        status = "DAILY_LEDGER_ERROR"
    elif expected is None or rows is None or "UNKNOWN_NO_DATA" in declarations.values():
        status = "UNKNOWN_NO_DATA"
    else:
        status = "DAILY_CONTINUITY_DECLARED_NOT_VERIFIED"
    return {"status": status, "expected_rows": expected, "actual_rows": None if rows is None else len(rows),
            "issues": tuple(issues), "declarations": declarations, "forecast_generated": False,
            "rows_written": False, **_no_authority()}


def describe_engineering_technical_instrument_daily_derivatives(*, samples: tuple[tuple[str, float | int | None], ...] | None = None) -> dict[str, Any]:
    """Computes reference delta, one-day delta, velocity and acceleration for explicitly supplied synthetic instrument samples only, requiring consecutive eligible dates and finite numeric inputs. Missing or discontinuous samples never become zero motion; rolling and native personal forecasting semantics remain outside scope."""
    from datetime import date
    from math import isfinite
    if samples is None:
        return {"status": "UNKNOWN_NO_DATA", "rows": (), "forecast_generated": False, **_no_authority()}
    if type(samples) is not tuple:
        raise ValueError("samples must be a tuple")
    rows = []
    prior_day = None
    prior_value = None
    prior_velocity = None
    baseline = None
    for sample in samples:
        if type(sample) is not tuple or len(sample) != 2:
            raise ValueError("sample must contain date and value")
        day, value = sample
        if type(day) is not str:
            raise ValueError("date must be ISO YYYY-MM-DD")
        parsed = date.fromisoformat(day)
        if parsed.isoformat() != day or (prior_day is not None and parsed <= prior_day):
            raise ValueError("dates must be canonical and strictly increasing")
        if value is not None and (type(value) not in (int, float) or not isfinite(value)):
            raise ValueError("value must be finite numeric or missing")
        if not rows:
            baseline = value
        ref_delta = value - baseline if value is not None and baseline is not None else None
        contiguous = prior_day is not None and (parsed - prior_day).days == 1
        delta = value - prior_value if contiguous and value is not None and prior_value is not None else None
        velocity = delta
        acceleration = velocity - prior_velocity if velocity is not None and prior_velocity is not None else None
        if any(v is not None and not isfinite(v) for v in (ref_delta, delta, acceleration)):
            raise ValueError("nonfinite derivative")
        rows.append({"day": day, "reference_delta": ref_delta, "daily_delta": delta,
                     "velocity": velocity, "acceleration": acceleration})
        prior_day, prior_value, prior_velocity = parsed, value, velocity
    return {"status": "INSTRUMENT_DERIVATIVES_COMPUTED" if rows else "UNKNOWN_NO_DATA",
            "rows": tuple(rows), "forecast_generated": False, **_no_authority()}


def describe_engineering_technical_instrument_baseline_live_separation(*, baseline_samples: tuple[tuple[str, float | int | None], ...] | None = None, live_samples: tuple[tuple[str, float | int | None], ...] | None = None) -> dict[str, Any]:
    """Keeps explicitly supplied synthetic equipment baseline and live instrument series separate, using the chronological derivative helper independently for each; reports same-day excursion only when both numeric values are present. Does not infer baseline from live readings or assess personal state."""
    from math import isfinite
    baseline = describe_engineering_technical_instrument_daily_derivatives(samples=baseline_samples)
    live = describe_engineering_technical_instrument_daily_derivatives(samples=live_samples)
    excursions = []
    if baseline_samples is not None and live_samples is not None:
        baseline_values = dict(baseline_samples)
        for day, value in live_samples:
            base = baseline_values.get(day)
            excursion = value - base if value is not None and base is not None else None
            if excursion is not None and not isfinite(excursion):
                raise ValueError("nonfinite excursion")
            excursions.append((day, excursion))
    return {"status": "SEPARATE_INSTRUMENT_SERIES" if baseline["rows"] and live["rows"] else "UNKNOWN_NO_DATA",
            "baseline_rows": baseline["rows"], "live_rows": live["rows"], "excursions": tuple(excursions),
            "baseline_inferred": False, "forecast_generated": False, **_no_authority()}


def describe_engineering_technical_target_window_validation(*, cutoff_day: str | None = None, target_start: str | None = None, target_end: str | None = None, anchor_day: str | None = None, horizon_valid: bool | None = None, ensemble_declared: bool | None = None) -> dict[str, Any]:
    """Validates an explicitly supplied synthetic equipment forecast cutoff, target window, and optional pre-window anchor, requiring declared source-horizon and ensemble provenance. Returns calendar offsets only for valid declarations; no model is fitted, forecast generated, personal state assessed or event date assumed."""
    from datetime import date

    def parse(value: str | None) -> date | None:
        if value is None:
            return None
        if type(value) is not str:
            raise ValueError("day must be ISO YYYY-MM-DD")
        result = date.fromisoformat(value)
        if result.isoformat() != value:
            raise ValueError("day must be ISO YYYY-MM-DD")
        return result

    cutoff, start, end, anchor = (parse(v) for v in (cutoff_day, target_start, target_end, anchor_day))
    declarations = _flags({"horizon_valid": horizon_valid, "ensemble_declared": ensemble_declared})
    issues = []
    if start is not None and end is not None and end < start:
        issues.append("REVERSED_TARGET_WINDOW")
    if cutoff is not None and any(v is not None and v < cutoff for v in (start, end, anchor)):
        issues.append("TARGET_BEFORE_CUTOFF")
    if anchor is not None and start is not None and anchor > start:
        issues.append("ANCHOR_AFTER_WINDOW_START")
    issues.extend(k for k, v in declarations.items() if v == "DECLARED_ABSENT")
    offsets = None
    if issues:
        status = "TARGET_WINDOW_DECLARATION_BLOCKED"
    elif None in (cutoff, start, end) or "UNKNOWN_NO_DATA" in declarations.values():
        status = "UNKNOWN_NO_DATA"
    else:
        status = "TARGET_WINDOW_DECLARED_NOT_VERIFIED"
        offsets = {"start_days": (start - cutoff).days, "end_days": (end - cutoff).days,
                   "inclusive_window_days": (end - start).days + 1,
                   "anchor_days": None if anchor is None else (anchor - cutoff).days}
    return {"status": status, "issues": tuple(issues), "declarations": declarations,
            "cutoff_day": cutoff_day, "target_start": target_start, "target_end": target_end,
            "anchor_day": anchor_day, "calendar_offsets": offsets, "forecast_generated": False,
            "model_fitted": False, "event_dates_assumed": False, **_no_authority()}


def describe_engineering_technical_ensemble_declarations(*, m0: bool | None = None, m1: bool | None = None, m2: bool | None = None, m3: bool | None = None, m4: bool | None = None, m5: bool | None = None, m6: bool | None = None) -> dict[str, Any]:
    """Report candidate availability declarations for a synthetic equipment test only."""
    declarations = _flags({"M0": m0, "M1": m1, "M2": m2, "M3": m3, "M4": m4, "M5": m5, "M6": m6})
    available = tuple(k for k, v in declarations.items() if v == "DECLARED_PRESENT")
    unknown = tuple(k for k, v in declarations.items() if v == "UNKNOWN_NO_DATA")
    status = ("CANDIDATES_DECLARED_NOT_VERIFIED" if available else
              "UNKNOWN_NO_DATA" if unknown else "NO_CANDIDATES_DECLARED")
    return {"status": status, "declarations": declarations, "available_candidates": available,
            "unknown_candidates": unknown, "model_fitted": False, "model_selected": False,
            "forecast_generated": False, **_no_authority()}


def describe_engineering_technical_backtest_provenance(*, chronological_split: bool | None = None, repeated_origins: bool | None = None, out_of_sample_scoring: bool | None = None, independent_review: bool | None = None) -> dict[str, Any]:
    """Check declarations about a non-personal equipment backtest, not its results."""
    declarations = _flags({"chronological_split": chronological_split, "repeated_origins": repeated_origins,
                           "out_of_sample_scoring": out_of_sample_scoring, "independent_review": independent_review})
    blocked = tuple(k for k, v in declarations.items() if v == "DECLARED_ABSENT")
    unknown = tuple(k for k, v in declarations.items() if v == "UNKNOWN_NO_DATA")
    status = "BACKTEST_DECLARATION_BLOCKED" if blocked else "UNKNOWN_NO_DATA" if unknown else "BACKTEST_DECLARED_NOT_VERIFIED"
    return {"status": status, "declarations": declarations, "blocked": blocked, "unknown": unknown,
            "model_selected": False, "weights_computed": False, "forecast_generated": False, **_no_authority()}


def describe_engineering_technical_extrapolation_guard(*, constant_acceleration_uncontrolled: bool | None = None, damping_reviewed: bool | None = None, horizon_reviewed: bool | None = None) -> dict[str, Any]:
    """Check an equipment extrapolation declaration without computing a trajectory."""
    declarations = _flags({"constant_acceleration_uncontrolled": constant_acceleration_uncontrolled,
                           "damping_reviewed": damping_reviewed, "horizon_reviewed": horizon_reviewed})
    blocked = (constant_acceleration_uncontrolled is True or damping_reviewed is False or horizon_reviewed is False)
    status = ("EXTRAPOLATION_DECLARATION_BLOCKED" if blocked else
              "UNKNOWN_NO_DATA" if "UNKNOWN_NO_DATA" in declarations.values() else
              "CONTROLS_DECLARED_NOT_VERIFIED")
    return {"status": status, "declarations": declarations, "trajectory_computed": False,
            "forecast_generated": False, **_no_authority()}


def describe_engineering_technical_instrument_range_guard(*, reading: float | None = None, lower_limit: float | None = None, upper_limit: float | None = None) -> dict[str, Any]:
    """Validate an explicitly supplied synthetic instrument reading, not a prediction."""
    import math
    for value in (reading, lower_limit, upper_limit):
        if value is not None:
            if type(value) not in (int, float):
                raise ValueError("instrument values must be finite numbers")
            try:
                finite = math.isfinite(value)
            except OverflowError:
                finite = False
            if not finite:
                raise ValueError("instrument values must be finite numbers")
    if lower_limit is not None and upper_limit is not None and lower_limit > upper_limit:
        raise ValueError("inverted instrument limits")
    if None in (reading, lower_limit, upper_limit):
        status = "UNKNOWN_NO_DATA"
    elif lower_limit <= reading <= upper_limit:
        status = "READING_WITHIN_DECLARED_LIMITS_NOT_VERIFIED"
    else:
        status = "READING_OUTSIDE_DECLARED_LIMITS"
    return {"status": status, "reading": reading, "lower_limit": lower_limit, "upper_limit": upper_limit,
            "reading_clipped": False, "forecast_generated": False, **_no_authority()}


def describe_engineering_technical_uncertainty_review(*, horizon_widening_reviewed: bool | None = None, regime_uncertainty_reviewed: bool | None = None, disagreement_reviewed: bool | None = None, coverage_reviewed: bool | None = None, excessive_disagreement: bool | None = None) -> dict[str, Any]:
    """Report explicit equipment test review declarations, without estimating uncertainty."""
    declarations = _flags({"horizon_widening_reviewed": horizon_widening_reviewed,
                           "regime_uncertainty_reviewed": regime_uncertainty_reviewed,
                           "disagreement_reviewed": disagreement_reviewed, "coverage_reviewed": coverage_reviewed})
    disagreement = _flags({"excessive_disagreement": excessive_disagreement})["excessive_disagreement"]
    if excessive_disagreement is True:
        status = "SINGLE_ESTIMATE_BLOCKED"
    elif "DECLARED_ABSENT" in declarations.values():
        status = "UNCERTAINTY_REVIEW_INCOMPLETE"
    elif excessive_disagreement is None or "UNKNOWN_NO_DATA" in declarations.values():
        status = "UNKNOWN_NO_DATA"
    else:
        status = "UNCERTAINTY_REVIEW_DECLARED_NOT_VERIFIED"
    return {"status": status, "declarations": declarations, "excessive_disagreement": disagreement,
            "confidence_score": None, "central_estimate": None, "forecast_generated": False, **_no_authority()}


def _engineering_calendar_day(value: str | None):
    """Parse only explicit canonical ISO calendar dates."""
    from datetime import date
    if value is None:
        return None
    if type(value) is not str:
        raise ValueError("day must be ISO YYYY-MM-DD")
    result = date.fromisoformat(value)
    if result.isoformat() != value:
        raise ValueError("day must be ISO YYYY-MM-DD")
    return result


def describe_engineering_technical_maintenance_start_state(*, inspection_day: str | None = None, prep_start: str | None = None, maintenance_day: str | None = None) -> dict[str, Any]:
    """Classify a synthetic equipment maintenance schedule, not human activity."""
    day, start, end = map(_engineering_calendar_day, (inspection_day, prep_start, maintenance_day))
    if start is not None and end is not None and start >= end:
        raise ValueError("preparation start must precede maintenance")
    if None in (day, start, end):
        status = "UNKNOWN_NO_DATA"
    elif day < start:
        status = "BEFORE_PREPARATION"
    elif day < end:
        status = "PREPARATION_WINDOW"
    else:
        status = "MAINTENANCE_DATE_REACHED"
    return {"status": status, "inspection_day": inspection_day, "prep_start": prep_start,
            "maintenance_day": maintenance_day, "actual_work_inferred": False,
            "forecast_generated": False, **_no_authority()}


def describe_engineering_technical_equipment_schedule_fraction(*, inspection_day: str | None = None, prep_start: str | None = None, maintenance_day: str | None = None, enabled: bool | None = None) -> dict[str, Any]:
    """Report elapsed synthetic maintenance schedule fraction, not actual progress."""
    _flags({"enabled": enabled})
    state = describe_engineering_technical_maintenance_start_state(
        inspection_day=inspection_day, prep_start=prep_start, maintenance_day=maintenance_day)
    fraction = None
    if enabled is False:
        status = "SCHEDULE_FRACTION_DISABLED"
    elif enabled is None or state["status"] == "UNKNOWN_NO_DATA":
        status = "UNKNOWN_NO_DATA"
    else:
        day, start, end = map(_engineering_calendar_day, (inspection_day, prep_start, maintenance_day))
        fraction = max(0.0, min(1.0, (day - start).days / (end - start).days))
        status = "CALENDAR_FRACTION_ONLY"
    return {"status": status, "calendar_fraction": fraction, "actual_completion": None,
            "observed_progress": None, "forecast_generated": False, **_no_authority()}


def describe_engineering_technical_equipment_schedule_phases(*, inspection_day: str | None = None, preparation_start: str | None = None, testing_start: str | None = None, maintenance_start: str | None = None) -> dict[str, Any]:
    """Classify declared equipment schedule phases only."""
    day, prep, test, maintenance = map(_engineering_calendar_day, (inspection_day, preparation_start, testing_start, maintenance_start))
    milestones = [v for v in (prep, test, maintenance) if v is not None]
    if any(a >= b for a, b in zip(milestones, milestones[1:])):
        raise ValueError("schedule milestones must be strictly increasing")
    if None in (day, prep, test, maintenance):
        phase = "UNKNOWN_NO_DATA"
    elif day < prep:
        phase = "BEFORE_PREPARATION"
    elif day < test:
        phase = "SCHEDULED_PREPARATION"
    elif day < maintenance:
        phase = "SCHEDULED_TESTING"
    else:
        phase = "MAINTENANCE_DATE_REACHED"
    return {"status": phase, "actual_work_inferred": False,
            "forecast_generated": False, **_no_authority()}


def describe_engineering_technical_equipment_milestone_marker(*, inspection_day: str | None = None, scheduled_milestone: str | None = None) -> dict[str, Any]:
    """A neutral equipment schedule marker, not evidence that work occurred."""
    day, milestone = map(_engineering_calendar_day, (inspection_day, scheduled_milestone))
    match = None if None in (day, milestone) else day == milestone
    status = "UNKNOWN_NO_DATA" if match is None else "MILESTONE_DATE_MATCH" if match else "MILESTONE_DATE_NOT_MATCHED"
    return {"status": status, "calendar_match": match, "actual_completion": None,
            "quality_inferred": False, "forecast_generated": False, **_no_authority()}


def describe_engineering_technical_equipment_test_availability(*, equipment_available: bool | None = None, test_bench_available: bool | None = None) -> dict[str, Any]:
    """Report equipment availability declarations without authorizing a test."""
    declarations = _flags({"equipment_available": equipment_available, "test_bench_available": test_bench_available})
    if "DECLARED_ABSENT" in declarations.values():
        status = "TEST_RESOURCE_UNAVAILABLE"
    elif "UNKNOWN_NO_DATA" in declarations.values():
        status = "UNKNOWN_NO_DATA"
    else:
        status = "TEST_RESOURCES_DECLARED_NOT_VERIFIED"
    return {"status": status, "declarations": declarations, "test_result": None,
            "test_failure_inferred": False, "test_authorized": False,
            "forecast_generated": False, **_no_authority()}


def describe_engineering_technical_equipment_site_constraints(*, equipment_at_test_site: bool | None = None, long_term_installation_feasible: bool | None = None) -> dict[str, Any]:
    """Keep a synthetic equipment test-site declaration separate from installation feasibility."""
    declarations = _flags({"equipment_at_test_site": equipment_at_test_site,
                           "long_term_installation_feasible": long_term_installation_feasible})
    return {"status": "UNKNOWN_NO_DATA" if "UNKNOWN_NO_DATA" in declarations.values() else "SITE_CONSTRAINTS_DECLARED_NOT_VERIFIED",
            "declarations": declarations, "installation_feasibility_inferred": False,
            "test_authorized": False, "forecast_generated": False, **_no_authority()}


def describe_engineering_technical_equipment_delivery_load(*, transport_load: bool | None = None, installation_load: bool | None = None, commissioning_load: bool | None = None) -> dict[str, Any]:
    """Record declared synthetic equipment delivery burdens without scoring readiness."""
    declarations = _flags({"transport_load": transport_load, "installation_load": installation_load,
                           "commissioning_load": commissioning_load})
    return {"status": "UNKNOWN_NO_DATA" if "UNKNOWN_NO_DATA" in declarations.values() else "DELIVERY_LOAD_DECLARED_NOT_VERIFIED",
            "declarations": declarations, "operating_reliability": None, "ready_for_operation": None,
            "forecast_generated": False, **_no_authority()}


def describe_engineering_technical_equipment_load_scenario_register(*, baseline_declared: bool | None = None, low_load_declared: bool | None = None, nominal_load_declared: bool | None = None, high_load_declared: bool | None = None, safety_review_declared: bool | None = None) -> dict[str, Any]:
    """Track synthetic equipment test scenario declarations, not simulation results."""
    declarations = _flags({"baseline": baseline_declared, "low": low_load_declared,
                           "nominal": nominal_load_declared, "high": high_load_declared,
                           "safety_review": safety_review_declared})
    if "DECLARED_ABSENT" in declarations.values():
        status = "SCENARIO_REGISTER_INCOMPLETE"
    elif "UNKNOWN_NO_DATA" in declarations.values():
        status = "UNKNOWN_NO_DATA"
    else:
        status = "SCENARIO_REGISTER_DECLARED_NOT_VERIFIED"
    return {"status": status, "declarations": declarations, "scenario_results": None,
            "baseline_modified": False, "safety_clearance_granted": False,
            "forecast_generated": False, **_no_authority()}


def describe_engineering_technical_equipment_recovery_review(*, peak_load_recorded: bool | None = None, recovery_observation_recorded: bool | None = None, fault_review_recorded: bool | None = None) -> dict[str, Any]:
    """Keep equipment load and recovery review declarations independent."""
    declarations = _flags({"peak_load": peak_load_recorded, "recovery_observation": recovery_observation_recorded,
                           "fault_review": fault_review_recorded})
    if "DECLARED_ABSENT" in declarations.values():
        status = "RECOVERY_REVIEW_INCOMPLETE"
    elif "UNKNOWN_NO_DATA" in declarations.values():
        status = "UNKNOWN_NO_DATA"
    else:
        status = "RECOVERY_REVIEW_DECLARED_NOT_VERIFIED"
    return {"status": status, "declarations": declarations, "recovery_latency": None,
            "fault_spread": None, "recovered": None, "safety_clearance_granted": False,
            "forecast_generated": False, **_no_authority()}


def describe_engineering_technical_forecast_authority_guard(*, presented_as_observation: bool | None = None, presented_as_personal_state: bool | None = None, presented_as_consent: bool | None = None, presented_as_deterministic_decision: bool | None = None, uncertainty_disclosed: bool | None = None) -> dict[str, Any]:
    """Reject forecast authority overreach; this guard does not validate any forecast."""
    declarations = _flags({"presented_as_observation": presented_as_observation,
                           "presented_as_personal_state": presented_as_personal_state,
                           "presented_as_consent": presented_as_consent,
                           "presented_as_deterministic_decision": presented_as_deterministic_decision,
                           "uncertainty_disclosed": uncertainty_disclosed})
    blocked = tuple(k for k, v in declarations.items() if
                    (k == "uncertainty_disclosed" and v == "DECLARED_ABSENT") or
                    (k != "uncertainty_disclosed" and v == "DECLARED_PRESENT"))
    if blocked:
        status = "FORECAST_AUTHORITY_OVERREACH_BLOCKED"
    elif "UNKNOWN_NO_DATA" in declarations.values():
        status = "UNKNOWN_NO_DATA"
    else:
        status = "AUTHORITY_LIMITS_DECLARED_NOT_VERIFIED"
    return {"status": status, "declarations": declarations, "blocked": blocked,
            "forecast_validated": False, "forecast_generated": False, **_no_authority()}


def describe_engineering_technical_equipment_calibration_log_review(*, run_version_recorded: bool | None = None, cutoff_recorded: bool | None = None, original_record_retained: bool | None = None, later_evaluation_separate: bool | None = None) -> dict[str, Any]:
    """Review declared synthetic equipment calibration-log properties only."""
    declarations = _flags({"run_version": run_version_recorded, "cutoff": cutoff_recorded,
                           "original_record_retained": original_record_retained,
                           "later_evaluation_separate": later_evaluation_separate})
    if "DECLARED_ABSENT" in declarations.values():
        status = "CALIBRATION_LOG_REVIEW_INCOMPLETE"
    elif "UNKNOWN_NO_DATA" in declarations.values():
        status = "UNKNOWN_NO_DATA"
    else:
        status = "CALIBRATION_LOG_DECLARED_NOT_VERIFIED"
    return {"status": status, "declarations": declarations, "record_persisted": False,
            "original_record_rewritten": False, "evaluation_computed": False,
            "forecast_generated": False, **_no_authority()}


def describe_engineering_technical_equipment_dependency_identity_review(*, used_head: str | None = None, expected_head: str | None = None, used_schema: str | None = None, expected_schema: str | None = None, used_cutoff: str | None = None, expected_cutoff: str | None = None) -> dict[str, Any]:
    """Compare declared equipment test dependencies, not live system identities."""
    for value in (used_head, expected_head, used_schema, expected_schema):
        if value is not None and (type(value) is not str or not value.strip() or value != value.strip()):
            raise ValueError("dependency identifier must be a nonblank trimmed string")
    cutoff_a, cutoff_b = map(_engineering_calendar_day, (used_cutoff, expected_cutoff))
    pairs = {"head": (used_head, expected_head), "schema": (used_schema, expected_schema),
             "cutoff": (cutoff_a, cutoff_b)}
    mismatches = tuple(k for k, (a, b) in pairs.items() if a is not None and b is not None and a != b)
    missing = tuple(k for k, (a, b) in pairs.items() if a is None or b is None)
    status = "DEPENDENCY_MISMATCH_BLOCKED" if mismatches else "UNKNOWN_NO_DATA" if missing else "DECLARED_IDENTITIES_MATCH_NOT_VERIFIED"
    return {"status": status, "mismatches": mismatches, "missing": missing,
            "live_dependencies_verified": False, "render_authorized": False,
            "forecast_generated": False, **_no_authority()}


def describe_engineering_technical_equipment_daily_series_review(*, start_day: str | None = None, end_day: str | None = None, observed_days: tuple[str, ...] | None = None, estimated_days: tuple[str, ...] | None = None) -> dict[str, Any]:
    """Review synthetic equipment calendar coverage without synthesizing rows."""
    start, end = map(_engineering_calendar_day, (start_day, end_day))
    if start is not None and end is not None and start > end:
        raise ValueError("calendar range reversed")
    issues = []
    missing = []
    for name, rows in (("observed", observed_days), ("estimated", estimated_days)):
        if rows is None:
            missing.append(name)
            continue
        if type(rows) is not tuple or any(type(v) is not str for v in rows):
            raise ValueError("calendar rows must be a tuple of ISO dates")
        days = tuple(map(_engineering_calendar_day, rows))
        if len(set(days)) != len(days):
            issues.append(name + "_DUPLICATE")
        if any(a >= b for a, b in zip(days, days[1:])):
            issues.append(name + "_ORDER")
        if start is not None and end is not None:
            expected = (end - start).days + 1
            if len(days) != expected or (days and (days[0] != start or days[-1] != end)):
                issues.append(name + "_COVERAGE")
            if any((b - a).days != 1 for a, b in zip(days, days[1:])):
                issues.append(name + "_DISCONTINUITY")
    status = ("DAILY_SERIES_REVIEW_BLOCKED" if issues else
              "UNKNOWN_NO_DATA" if missing or start is None or end is None else
              "CALENDAR_COVERAGE_MATCH_NOT_VERIFIED")
    return {"status": status, "issues": tuple(issues), "missing_series": tuple(missing),
            "rows_synthesized": False, "estimates_promoted": False,
            "forecast_generated": False, **_no_authority()}


def describe_engineering_technical_equipment_sampling_review(*, tolerance_order_checked: bool | None = None, seed_recorded: bool | None = None, safety_limits_fixed: bool | None = None, uncertainty_only: bool | None = None) -> dict[str, Any]:
    """Review synthetic instrument sampling declarations without executing a sampler."""
    declarations = _flags({"tolerance_order": tolerance_order_checked, "seed": seed_recorded,
                           "safety_limits_fixed": safety_limits_fixed, "uncertainty_only": uncertainty_only})
    if "DECLARED_ABSENT" in declarations.values():
        status = "SAMPLING_REVIEW_BLOCKED"
    elif "UNKNOWN_NO_DATA" in declarations.values():
        status = "UNKNOWN_NO_DATA"
    else:
        status = "SAMPLING_CONFIGURATION_DECLARED_NOT_VERIFIED"
    return {"status": status, "declarations": declarations, "draws_executed": 0,
            "sampling_executed": False, "safety_limits_modified": False,
            "forecast_generated": False, **_no_authority()}


def describe_engineering_technical_equipment_quantity_manifest(*, source_readings: str | None = None, safety_limits: str | None = None, instrument_tolerance: str | None = None, test_load_uncertainty: str | None = None) -> dict[str, Any]:
    """Validate declared fixed or sampled synthetic equipment quantities."""
    declarations = {"source_readings": source_readings, "safety_limits": safety_limits,
                    "instrument_tolerance": instrument_tolerance, "test_load_uncertainty": test_load_uncertainty}
    for value in declarations.values():
        if value is not None and (type(value) is not str or value not in ("FIXED", "SAMPLED")):
            raise ValueError("quantity declaration must be FIXED, SAMPLED or unknown")
    blocked = tuple(k for k in ("source_readings", "safety_limits") if declarations[k] == "SAMPLED")
    unknown = tuple(k for k, v in declarations.items() if v is None)
    status = ("QUANTITY_MANIFEST_BLOCKED" if blocked else "UNKNOWN_NO_DATA" if unknown else
              "QUANTITY_MANIFEST_DECLARED_NOT_VERIFIED")
    return {"status": status, "declarations": declarations, "blocked": blocked, "unknown": unknown,
            "sampling_executed": False, "safety_limits_modified": False,
            "forecast_generated": False, **_no_authority()}


def describe_engineering_equipment_direction_mix_review(*, direction_mix_declared: bool | None = None, capacity_separate: bool | None = None, shared_multiplier: bool | None = None, input_supported: bool | None = None) -> dict[str, Any]:
    """Review synthetic equipment test configuration without simulation."""
    declarations = _flags({"direction_mix_declared": direction_mix_declared, "capacity_separate": capacity_separate,
                           "shared_multiplier": shared_multiplier, "input_supported": input_supported})
    blocked = capacity_separate is False or shared_multiplier is True or input_supported is False or direction_mix_declared is False
    status = "DIRECTION_MIX_BLOCKED" if blocked else "UNKNOWN_NO_DATA" if None in (direction_mix_declared, capacity_separate, shared_multiplier, input_supported) else "DIRECTION_MIX_DECLARED_NOT_VERIFIED"
    return {"status": status, "declarations": declarations, "simulation_executed": False,
            "forecast_generated": False, **_no_authority()}


def describe_engineering_equipment_achievement_distribution(*, passed: int | None = None, partial: int | None = None, failed: int | None = None, total: int | None = None, evidence_bound_declared: bool | None = None) -> dict[str, Any]:
    """Check a declared non-personal equipment outcome count distribution."""
    counts = {"passed": passed, "partial": partial, "failed": failed, "total": total}
    for count in counts.values():
        if count is not None and (type(count) is not int or count < 0):
            raise ValueError("equipment counts must be nonnegative integers or unknown")
    _flags({"evidence_bound_declared": evidence_bound_declared})
    known = all(value is not None for value in counts.values())
    blocked = evidence_bound_declared is False or (known and (total == 0 or passed + partial + failed != total))
    status = "DISTRIBUTION_BLOCKED" if blocked else "UNKNOWN_NO_DATA" if not known or evidence_bound_declared is None else "DISTRIBUTION_DECLARED_NOT_VERIFIED"
    distribution = {key: counts[key] / total for key in ("passed", "partial", "failed")} if status == "DISTRIBUTION_DECLARED_NOT_VERIFIED" else None
    return {"status": status, "counts": counts, "distribution": distribution, "forecast_generated": False, **_no_authority()}


def describe_engineering_equipment_branch_bounds(*, lower: int | None = None, central: int | None = None, upper: int | None = None, confidence_declared: bool | None = None, rationale_declared: bool | None = None) -> dict[str, Any]:
    """Review explicit synthetic equipment test count bounds without forecasting."""
    bounds = {"lower": lower, "central": central, "upper": upper}
    for value in bounds.values():
        if value is not None and (type(value) is not int or value < 0):
            raise ValueError("equipment bounds must be nonnegative integers or unknown")
    declarations = _flags({"confidence_declared": confidence_declared, "rationale_declared": rationale_declared})
    known = all(value is not None for value in bounds.values())
    inverted = any(a is not None and b is not None and a > b for a, b in ((lower, central), (central, upper), (lower, upper)))
    blocked = inverted or confidence_declared is False or rationale_declared is False
    status = "BRANCH_BOUNDS_BLOCKED" if blocked else "UNKNOWN_NO_DATA" if not known or None in (confidence_declared, rationale_declared) else "BRANCH_BOUNDS_DECLARED_NOT_VERIFIED"
    return {"status": status, "bounds": bounds, "declarations": declarations, "forecast_generated": False, **_no_authority()}


def describe_engineering_equipment_counterfactual_isolation(*, source_type: str | None = None, observed_intake_requested: bool | None = None) -> dict[str, Any]:
    """Review synthetic equipment source isolation; never grant evidence intake."""
    if source_type is not None and (type(source_type) is not str or source_type not in ("OBSERVED", "DERIVED", "COUNTERFACTUAL")):
        raise ValueError("unknown equipment source type")
    _flags({"observed_intake_requested": observed_intake_requested})
    blocked = source_type in ("DERIVED", "COUNTERFACTUAL") and observed_intake_requested is True
    status = "SOURCE_ISOLATION_BLOCKED" if blocked else "UNKNOWN_NO_DATA" if source_type is None or observed_intake_requested is None else "SOURCE_ISOLATION_DECLARED_NOT_VERIFIED"
    return {"status": status, "source_type": source_type, "observed_intake_requested": observed_intake_requested,
            "observed_intake_granted": False, "source_promoted": False, "forecast_generated": False, **_no_authority()}


def describe_engineering_equipment_calibration_history_mode(*, write_mode: str | None = None, prior_receipts_preserved: bool | None = None, new_receipt_unique: bool | None = None) -> dict[str, Any]:
    """Review synthetic equipment calibration history without persisting records."""
    if write_mode is not None and (type(write_mode) is not str or write_mode not in ("APPEND", "REPLACE")):
        raise ValueError("write mode must be APPEND, REPLACE or unknown")
    declarations = _flags({"prior_receipts_preserved": prior_receipts_preserved, "new_receipt_unique": new_receipt_unique})
    blocked = write_mode == "REPLACE" or prior_receipts_preserved is False or new_receipt_unique is False
    status = "HISTORY_MODE_BLOCKED" if blocked else "UNKNOWN_NO_DATA" if None in (write_mode, prior_receipts_preserved, new_receipt_unique) else "HISTORY_MODE_DECLARED_NOT_VERIFIED"
    return {"status": status, "write_mode": write_mode, "declarations": declarations,
            "write_executed": False, "receipt_promoted": False, "forecast_generated": False, **_no_authority()}


def describe_engineering_hidden_state_policy_guard(*, policy_declared: bool | None = None, hidden_inference_prohibited: bool | None = None, unobserved_as_fact: bool | None = None) -> dict[str, Any]:
    """Check a synthetic policy declaration; never infer hidden state."""
    declarations = _flags({"policy_declared": policy_declared, "hidden_inference_prohibited": hidden_inference_prohibited, "unobserved_as_fact": unobserved_as_fact})
    blocked = policy_declared is False or hidden_inference_prohibited is False or unobserved_as_fact is True
    status = "HIDDEN_STATE_POLICY_BLOCKED" if blocked else "UNKNOWN_NO_DATA" if None in (policy_declared, hidden_inference_prohibited, unobserved_as_fact) else "HIDDEN_STATE_POLICY_DECLARED_NOT_VERIFIED"
    return {"status": status, "declarations": declarations, "hidden_state_inferred": False,
            "simulation_executed": False, "forecast_generated": False, **_no_authority()}


def describe_engineering_retrieval_absence_guard(*, record_retrieved: bool | None = None, absence_claim_from_retrieval: bool | None = None) -> dict[str, Any]:
    """Missing synthetic records do not establish that an event did not occur."""
    declarations = _flags({"record_retrieved": record_retrieved, "absence_claim_from_retrieval": absence_claim_from_retrieval})
    blocked = absence_claim_from_retrieval is True
    status = ("RETRIEVAL_ABSENCE_CLAIM_BLOCKED" if blocked else
              "PENDING_NO_SOURCE" if record_retrieved is False else
              "UNKNOWN_NO_DATA" if None in (record_retrieved, absence_claim_from_retrieval) else
              "RETRIEVAL_DECLARED_NOT_VERIFIED")
    return {"status": status, "declarations": declarations, "event_occurrence": "UNKNOWN_NO_DATA",
            "event_absence_inferred": False, "forecast_generated": False, **_no_authority()}


def describe_engineering_literal_source_guard(*, literal_source_available: bool | None = None, interpretation_separate: bool | None = None, interpretation_substituted: bool | None = None) -> dict[str, Any]:
    """Review provenance declarations without ingesting or interpreting text."""
    declarations = _flags({"literal_source_available": literal_source_available, "interpretation_separate": interpretation_separate, "interpretation_substituted": interpretation_substituted})
    blocked = interpretation_separate is False or interpretation_substituted is True
    status = ("LITERAL_SOURCE_BLOCKED" if blocked else
              "PENDING_NO_SOURCE" if literal_source_available is False else
              "UNKNOWN_NO_DATA" if None in (literal_source_available, interpretation_separate, interpretation_substituted) else
              "LITERAL_SOURCE_DECLARED_NOT_VERIFIED")
    return {"status": status, "declarations": declarations, "interpretation_promoted": False,
            "transcript_authenticated": False, "forecast_generated": False, **_no_authority()}


def describe_engineering_sparse_log_coverage_guard(*, logged_records: int | None = None, coverage_complete: bool | None = None, volume_claim_from_log: bool | None = None) -> dict[str, Any]:
    """Separate synthetic log counts from actual event volume."""
    if logged_records is not None and (type(logged_records) is not int or logged_records < 0):
        raise ValueError("log count must be a nonnegative integer or unknown")
    declarations = _flags({"coverage_complete": coverage_complete, "volume_claim_from_log": volume_claim_from_log})
    blocked = volume_claim_from_log is True
    status = ("LOG_VOLUME_CLAIM_BLOCKED" if blocked else
              "UNKNOWN_NO_DATA" if None in (logged_records, coverage_complete, volume_claim_from_log) else
              "PARTIAL_LOG_COVERAGE" if coverage_complete is False else
              "LOG_COVERAGE_DECLARED_NOT_VERIFIED")
    return {"status": status, "logged_records": logged_records, "declarations": declarations,
            "actual_event_count": None, "event_volume_inferred": False, "forecast_generated": False, **_no_authority()}


def describe_engineering_unsampled_telemetry_guard(*, startup_observed: bool | None = None, voltage_sampled: bool | None = None, temperature_sampled: bool | None = None, vibration_sampled: bool | None = None, default_substitution: bool | None = None) -> dict[str, Any]:
    """Keep synthetic equipment telemetry sampling coverage independent."""
    declarations = _flags({"startup_observed": startup_observed, "voltage_sampled": voltage_sampled, "temperature_sampled": temperature_sampled, "vibration_sampled": vibration_sampled, "default_substitution": default_substitution})
    channels = {key: "SAMPLE_DECLARED_NOT_VERIFIED" if value is True else "UNSAMPLED" if value is False else "UNKNOWN_NO_DATA" for key, value in {"voltage": voltage_sampled, "temperature": temperature_sampled, "vibration": vibration_sampled}.items()}
    status = ("TELEMETRY_DEFAULT_BLOCKED" if default_substitution is True else
              "UNKNOWN_NO_DATA" if default_substitution is None or startup_observed is None or "UNKNOWN_NO_DATA" in channels.values() else
              "PARTIAL_TELEMETRY_COVERAGE" if "UNSAMPLED" in channels.values() else
              "TELEMETRY_COVERAGE_DECLARED_NOT_VERIFIED")
    return {"status": status, "declarations": declarations, "channels": channels,
            "measurement_values": dict.fromkeys(channels), "defaults_applied": False,
            "forecast_generated": False, **_no_authority()}


def describe_engineering_stale_configuration_repair_guard(*, stale_premise_detected: bool | None = None, current_configuration_checked: bool | None = None, stale_operation_interrupted: bool | None = None, recurrence_eliminated_claimed: bool | None = None) -> dict[str, Any]:
    """Review a synthetic stale-configuration repair without modifying equipment."""
    declarations = _flags({"stale_premise_detected": stale_premise_detected, "current_configuration_checked": current_configuration_checked, "stale_operation_interrupted": stale_operation_interrupted, "recurrence_eliminated_claimed": recurrence_eliminated_claimed})
    blocked = recurrence_eliminated_claimed is True or (stale_premise_detected is True and (current_configuration_checked is False or stale_operation_interrupted is False))
    status = ("CONFIGURATION_REPAIR_BLOCKED" if blocked else
              "UNKNOWN_NO_DATA" if None in (stale_premise_detected, current_configuration_checked, stale_operation_interrupted, recurrence_eliminated_claimed) else
              "NO_STALE_PREMISE_DECLARED" if stale_premise_detected is False else
              "CONFIGURATION_REPAIR_DECLARED_NOT_VERIFIED")
    return {"status": status, "declarations": declarations, "recurrence_eliminated": False,
            "repair_executed": False, "forecast_generated": False, **_no_authority()}


def describe_engineering_localized_configuration_scope_guard(*, local_correction_declared: bool | None = None, global_conclusion_requested: bool | None = None, broader_evidence_declared: bool | None = None) -> dict[str, Any]:
    """Review scope of synthetic configuration corrections, without expansion."""
    declarations = _flags({"local_correction_declared": local_correction_declared, "global_conclusion_requested": global_conclusion_requested, "broader_evidence_declared": broader_evidence_declared})
    blocked = global_conclusion_requested is True and broader_evidence_declared is not True
    status = ("GLOBAL_SCOPE_BLOCKED" if blocked else
              "UNKNOWN_NO_DATA" if None in (local_correction_declared, global_conclusion_requested, broader_evidence_declared) else
              "BROADER_SCOPE_REVIEW_REQUIRED" if global_conclusion_requested else
              "LOCAL_CORRECTION_DECLARED_NOT_VERIFIED" if local_correction_declared else
              "NO_LOCAL_CORRECTION_DECLARED")
    return {"status": status, "declarations": declarations, "global_conclusion_installed": False,
            "local_restriction_overridden": False, "forecast_generated": False, **_no_authority()}


def describe_engineering_localized_calibration_hold_guard(*, local_correction_declared: bool | None = None, aggregate_decrease_requested: bool | None = None, broader_evidence_declared: bool | None = None) -> dict[str, Any]:
    """Review synthetic equipment calibration changes without applying them."""
    declarations = _flags({"local_correction_declared": local_correction_declared, "aggregate_decrease_requested": aggregate_decrease_requested, "broader_evidence_declared": broader_evidence_declared})
    blocked = aggregate_decrease_requested is True and broader_evidence_declared is not True
    status = ("AGGREGATE_CHANGE_BLOCKED" if blocked else
              "UNKNOWN_NO_DATA" if None in (local_correction_declared, aggregate_decrease_requested, broader_evidence_declared) else
              "INDEPENDENT_CALIBRATION_REVIEW_REQUIRED" if aggregate_decrease_requested else
              "CALIBRATION_HOLD_DECLARED")
    return {"status": status, "declarations": declarations, "calibration_changed": False,
            "local_restriction_overridden": False, "forecast_generated": False, **_no_authority()}


def describe_engineering_repair_acknowledgment_guard(*, notice_delivered: bool | None = None, response_received: bool | None = None, closure_claim_from_silence: bool | None = None) -> dict[str, Any]:
    """A synthetic repair notice without response never establishes closure."""
    declarations = _flags({"notice_delivered": notice_delivered, "response_received": response_received, "closure_claim_from_silence": closure_claim_from_silence})
    status = ("SILENCE_CONCLUSION_BLOCKED" if closure_claim_from_silence is True else
              "UNKNOWN_NO_DATA" if None in (notice_delivered, response_received, closure_claim_from_silence) else
              "RESPONSE_REVIEW_REQUIRED" if response_received else
              "DELIVERED_NO_RESPONSE_UNRESOLVED" if notice_delivered else
              "DELIVERY_UNCONFIRMED_UNRESOLVED")
    return {"status": status, "declarations": declarations, "acceptance_inferred": False,
            "rejection_inferred": False, "agreement_inferred": False, "closure_inferred": False,
            "forecast_generated": False, **_no_authority()}
