"""CAP-214 canonical Learning Thor 28-section dashboard, read-only projection.

A faithful structural migration of LT-GE-DASHBOARD-SCHEMA-1.2.
A section is always present even when source data is unknown. This renderer
never synthesizes observation, invokes a workflow, or promotes a derived value
to source evidence. Subsequent CAP-215..237 panels own deeper domain parity.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Mapping

from services.relational.msc_morning_operating_brief import build_morning_operating_brief
from services.relational.msc_current_heads_panel import HEAD_FIELDS, build_current_heads_panel
from services.relational.msc_data_horizons_panel import build_data_horizons_panel
from services.relational.msc_system_health_panel import build_system_health_panel
from services.relational.msc_thor_runtime_panel import build_thor_runtime_panel
from services.relational.msc_observable_counterpart_panel import build_observable_counterpart_panel
from services.relational.msc_relationship_wall_panel import build_relationship_wall_panel
from services.relational.msc_boundary_gate_panel import build_boundary_gate_panel
from services.relational.msc_temporal_context_panel import build_temporal_context_panel
from services.relational.msc_trajectory_panel import build_trajectory_panel
from services.relational.msc_calibration_overlay_panel import build_calibration_overlay_panel
from services.relational.msc_weekly_objective_panel import build_weekly_objective_panel
from services.relational.msc_unknowns_confidence_panel import build_unknowns_confidence_panel
from services.relational.msc_persistence_writeback_panel import (
    WRITEBACK_FIELDS, build_persistence_writeback_panel,
)
from services.relational.msc_final_run_receipt_panel import build_final_run_receipt_panel
from services.relational.msc_live_wall_tracker_report import build_live_wall_tracker_report
from services.relational.msc_formal_eod_master_wall_report import build_formal_eod_master_wall_report
from services.relational.msc_historical_wall_report import build_historical_wall_report
from services.relational.msc_historical_live_comparison_report import build_historical_live_comparison_report
from services.relational.msc_prediction_register_report import build_prediction_register_report
from services.relational.msc_calibration_audit_report import build_calibration_audit_report
from services.relational.msc_repair_regression_report import build_repair_regression_report
from services.relational.msc_evidence_provenance_inspector import build_evidence_provenance_inspector

SCHEMA = "MSC-RELATIONAL-CANONICAL-DASHBOARD-1.0"
SOURCE_SCHEMA = "LT-GE-DASHBOARD-SCHEMA-1.2"
ERROR = "MSC-CANONICAL-DASHBOARD-214"
SOURCE_PATH = Path(__file__).with_name("msc_canonical_dashboard_schema.json")
STATES = frozenset({"UNKNOWN", "NO_OP", "NOT_APPLICABLE", "PARTIAL"})
# Canonical registry is the single source of dashboard section wiring.
# Each key names a read-only, relation-scoped output from a known state projection
# or explicit future input. Presence alone never proves full domain parity.
SECTION_REGISTRY: tuple[tuple[str, str, tuple[str, ...]], ...] = (
    ("BOOT_STATUS", "Runtime", ("boot_status",)),
    ("PRE_ANALYTIC_BOOT_RECEIPT", "Runtime", ("pre_analytic_boot_receipt",)),
    ("DAY_ROLLOVER_STATUS", "Runtime", ("day_rollover_status",)),
    ("CURRENT_HEADS", "Runtime", ("current_heads",)),
    ("DATA_HORIZONS", "Runtime", ("data_horizons", "events")),
    ("SYSTEM_HEALTH", "Runtime", ("system_health",)),
    ("THOR_RUNTIME", "Runtime", ("thor_runtime",)),
    ("ELLIE_OBSERVABLE_CONTEXT", "Evidence", ("counterpart_observable_context",)),
    ("SHARED_INTERFACE", "Evidence", ("shared_interface",)),
    ("R_S_ACTION_SENSORS", "Evidence", ("r_s_action_sensors",)),
    ("RELATIONSHIP_WALL", "State", ("relationship_wall", "snapshots")),
    ("DC_DIAGNOSTIC_AND_RC_CONTROLLER", "State", ("dc_diagnostic_and_rc_controller",)),
    ("BOUNDARY_AND_GATES", "State", ("active_gates",)),
    ("TEMPORAL_CONTEXT_AND_WINDOWS", "State", ("temporal_context_and_windows",)),
    ("TRAJECTORY_DELTA_VELOCITY_ACCELERATION", "State", ("trajectory_delta_velocity_acceleration",)),
    ("AFF_LOCAL_ESCALATION_AND_CONVERSATION_AFFORDANCE", "State", ("aff_local_escalation_and_conversation_affordance",)),
    ("R_TRANSMISSION_METRICS", "State", ("r_transmission_metrics",)),
    ("SENSOR_WALL_COCALIBRATION", "State", ("sensor_wall_cocalibration",)),
    ("CALIBRATION_LIVE_OVERLAY", "Calibration", ("calibration_live_overlay",)),
    ("WEEKLY_GROWTH_OBJECTIVE", "Growth", ("weekly_growth_objective",)),
    ("SIRIUS_SUSTAINABILITY", "Growth", ("sirius_sustainability",)),
    ("GROWTH_CANDIDATE_COMPETITION", "Growth", ("growth_candidate_competition",)),
    ("SELECTED_OBJECTIVE", "Growth", ("selected_objective",)),
    ("UNKNOWNS_AND_CONFIDENCE", "Audit", ("unknowns_and_confidence",)),
    ("MORNING_OPERATING_BRIEF", "Reports", ("morning_operating_brief",)),
    ("PERSISTENCE_RESULT", "Audit", ("persistence_result",)),
    ("WRITEBACK_VERIFICATION", "Audit", ("writeback_verification",)),
    ("FINAL_RUN_RECEIPT", "Audit", ("final_run_receipt",)),
)


def _source_contract() -> dict[str, Any]:
    doc = json.loads(SOURCE_PATH.read_text(encoding="utf-8"))
    expected = [name for name, _, _ in SECTION_REGISTRY]
    if doc.get("schema") != SOURCE_SCHEMA or doc.get("required_sections") != expected:
        raise RuntimeError(ERROR + ": source section order/registry drift")
    if doc.get("current_head_fields") != list(HEAD_FIELDS) or doc.get("writeback_fields") != list(WRITEBACK_FIELDS):
        raise RuntimeError(ERROR + ": source field contract drift")
    policy = doc.get("field_contract") or {}
    if not policy.get("every_section_required") or policy.get("silent_omission") != "FAIL_GE2_DASH_CONTRACT_015":
        raise RuntimeError(ERROR + ": required section firewall disabled")
    if set(policy.get("missing_data_render_as") or []) != STATES:
        raise RuntimeError(ERROR + ": missing data status contract drift")
    if not policy.get("feature_sections_derived_from_registry") or not policy.get("field_by_field_audit_required_before_pass"):
        raise RuntimeError(ERROR + ": registry or per-field audit disabled")
    return doc


def _available(value: Any) -> bool:
    if value is None:
        return False
    if isinstance(value, (list, dict, str)):
        return bool(value)
    return True  # A provided 0 or False is an actual value, not missing evidence.


def _field_audit(source: Mapping[str, Any] | None, fields: tuple[str, ...], *, missing_status: str = "UNKNOWN") -> list[dict[str, Any]]:
    return [
        {
            "field_id": key,
            "status": "PARTIAL" if source is not None and key in source and _available(source[key]) else missing_status,
            "source_present": bool(source is not None and key in source and _available(source[key])),
            "value": source[key] if source is not None and key in source and _available(source[key]) else None,
        }
        for key in fields
    ]


def build_canonical_dashboard(
    *,
    relation_id: str | None = None,
    relational_state: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """Project known relation-scoped fields. No model inference, source mutation, or fake head."""
    source = _source_contract()
    relation_id = str(relation_id or "").strip() or None
    if relation_id is not None and len(relation_id) > 300:
        raise ValueError(ERROR + ": invalid relation scope")
    if relational_state is not None and (
        not relation_id or relational_state.get("ok") is not True
        or not isinstance(relational_state.get("relations"), list)
        or len(relational_state["relations"]) != 1
        or relational_state["relations"][0].get("relation_id") != relation_id
    ):
        raise ValueError(ERROR + ": requires a verified matching relation-scoped state")
    state: Mapping[str, Any] = relational_state or {}
    sections: list[dict[str, Any]] = []
    for ordinal, (key, group, source_keys) in enumerate(SECTION_REGISTRY, 1):
        found = [(name, state[name]) for name in source_keys if name in state and _available(state[name])]
        if not relation_id:
            status = "NO_OP"  # Explicitly unbound, not a claim of no source data.
        elif found:
            status = "PARTIAL"  # Presence is not 28-section domain validation.
        else:
            status = "UNKNOWN"
        morning_brief = (build_morning_operating_brief(relation_id=relation_id, relational_state=relational_state)
                         if key == "MORNING_OPERATING_BRIEF" else None)
        current_heads_panel = (build_current_heads_panel(relation_id=relation_id, relational_state=relational_state)
                               if key == "CURRENT_HEADS" else None)
        data_horizons_panel = (build_data_horizons_panel(relation_id=relation_id, relational_state=relational_state)
                               if key == "DATA_HORIZONS" else None)
        system_health_panel = (build_system_health_panel(relation_id=relation_id, relational_state=relational_state)
                               if key == "SYSTEM_HEALTH" else None)
        thor_runtime_panel = (build_thor_runtime_panel(relation_id=relation_id, relational_state=relational_state)
                              if key == "THOR_RUNTIME" else None)
        counterpart_panel = (build_observable_counterpart_panel(relation_id=relation_id, relational_state=relational_state)
                             if key == "ELLIE_OBSERVABLE_CONTEXT" else None)
        relationship_wall_panel = (build_relationship_wall_panel(relation_id=relation_id, relational_state=relational_state)
                                   if key == "RELATIONSHIP_WALL" else None)
        boundary_gate_panel = (build_boundary_gate_panel(relation_id=relation_id, relational_state=relational_state)
                               if key == "BOUNDARY_AND_GATES" else None)
        temporal_context_panel = (build_temporal_context_panel(relation_id=relation_id, relational_state=relational_state)
                                  if key == "TEMPORAL_CONTEXT_AND_WINDOWS" else None)
        trajectory_panel = (build_trajectory_panel(relation_id=relation_id, relational_state=relational_state)
                            if key == "TRAJECTORY_DELTA_VELOCITY_ACCELERATION" else None)
        calibration_overlay_panel = (build_calibration_overlay_panel(
            relation_id=relation_id, relational_state=relational_state)
            if key == "CALIBRATION_LIVE_OVERLAY" else None)
        weekly_objective_panel = (build_weekly_objective_panel(
            relation_id=relation_id, relational_state=relational_state)
            if key == "WEEKLY_GROWTH_OBJECTIVE" else None)
        unknowns_confidence_panel = (build_unknowns_confidence_panel(
            relation_id=relation_id, relational_state=relational_state)
            if key == "UNKNOWNS_AND_CONFIDENCE" else None)
        persistence_writeback_panel = (build_persistence_writeback_panel(
            section_id=key, relation_id=relation_id, relational_state=relational_state)
            if key in ("PERSISTENCE_RESULT", "WRITEBACK_VERIFICATION") else None)
        final_run_receipt_panel = (build_final_run_receipt_panel(
            relation_id=relation_id, relational_state=relational_state)
            if key == "FINAL_RUN_RECEIPT" else None)
        if morning_brief is not None:
            status = morning_brief["status"]
        elif current_heads_panel is not None:
            status = current_heads_panel["status"]
        elif data_horizons_panel is not None:
            status = data_horizons_panel["status"]
        elif system_health_panel is not None:
            status = system_health_panel["status"]
        elif thor_runtime_panel is not None:
            status = thor_runtime_panel["status"]
        elif counterpart_panel is not None:
            status = counterpart_panel["status"]
        elif relationship_wall_panel is not None:
            status = relationship_wall_panel["status"]
        elif boundary_gate_panel is not None:
            status = boundary_gate_panel["status"]
        elif temporal_context_panel is not None:
            status = temporal_context_panel["status"]
        elif trajectory_panel is not None:
            status = trajectory_panel["status"]
        elif calibration_overlay_panel is not None:
            status = calibration_overlay_panel["status"]
        elif weekly_objective_panel is not None:
            status = weekly_objective_panel["status"]
        elif unknowns_confidence_panel is not None:
            status = unknowns_confidence_panel["status"]
        elif persistence_writeback_panel is not None:
            status = persistence_writeback_panel["status"]
        elif final_run_receipt_panel is not None:
            status = final_run_receipt_panel["status"]
        # CAP-228 owns the redacted nine-field writeback audit; never stage raw
        # receipt or horizon values in generic canonical field projections.
        field_contract = HEAD_FIELDS if key == "CURRENT_HEADS" else ()
        field_source = state.get(source_keys[0]) if source_keys else None
        if field_contract and not isinstance(field_source, dict):
            field_source = None
        fields = _field_audit(field_source, field_contract, missing_status="NO_OP" if not relation_id else "UNKNOWN") if field_contract else [
            {"field_id": "section_payload", "status": status, "source_present": bool(found), "value": None}
        ]
        if morning_brief is not None:
            fields = morning_brief["slots"]
        elif current_heads_panel is not None:
            # HEAD values must not leak through the canonical field audit.
            fields = current_heads_panel["slots"]
        elif data_horizons_panel is not None:
            # Never turn raw event records into a certified historical horizon.
            fields = data_horizons_panel["slots"]
        elif system_health_panel is not None:
            # Health availability is not a passing health check or evidence.
            fields = system_health_panel["slots"]
        elif thor_runtime_panel is not None:
            # Neither state contents nor invented Thor runtime outcomes are exported.
            fields = thor_runtime_panel["slots"]
        elif counterpart_panel is not None:
            # Never expose counterpart private content or infer internal state.
            fields = counterpart_panel["slots"]
        elif relationship_wall_panel is not None:
            # Snapshot/wall availability is not certified relationship state.
            fields = relationship_wall_panel["slots"]
        elif boundary_gate_panel is not None:
            # A gate source list is not consent or a passed boundary.
            fields = boundary_gate_panel["slots"]
        elif temporal_context_panel is not None:
            # A temporal source object is not a valid observed timestamp or window.
            fields = temporal_context_panel["slots"]
        elif trajectory_panel is not None:
            # An opaque source is not a measured delta, velocity or acceleration.
            fields = trajectory_panel["slots"]
        elif calibration_overlay_panel is not None:
            # Source availability is not verified calibration or owner promotion.
            fields = calibration_overlay_panel["slots"]
        elif weekly_objective_panel is not None:
            # Historical/source objective content is not a current activated plan.
            fields = weekly_objective_panel["slots"]
        elif unknowns_confidence_panel is not None:
            # Missing evidence is neither negative evidence nor calibrated confidence.
            fields = unknowns_confidence_panel["slots"]
        elif persistence_writeback_panel is not None:
            # Receipt and horizon availability cannot certify durable writeback.
            fields = persistence_writeback_panel["slots"]
        elif final_run_receipt_panel is not None:
            # Source receipt presence cannot certify a complete, native run.
            fields = final_run_receipt_panel["slots"]
        # Do not disclose uncontrolled raw source text or infer counterpart internals.
        available_sources = [
            {"source_key": name, "record_count": len(value) if isinstance(value, (list, dict)) else None,
             "source_tier": "READ_ONLY_SOURCE_REFERENCE", "promoted_to_evidence": False}
            for name, value in found
        ]
        sections.append({
            "ordinal": ordinal,
            "section_id": key,
            "title": key.replace("_", " ").title(),
            "group": group,
            "status": status,
            "available_sources": available_sources,
            "field_audit": fields,
            **({"panel_output": morning_brief} if morning_brief is not None else {}),
            **({"panel_output": current_heads_panel} if current_heads_panel is not None else {}),
            **({"panel_output": data_horizons_panel} if data_horizons_panel is not None else {}),
            **({"panel_output": system_health_panel} if system_health_panel is not None else {}),
            **({"panel_output": thor_runtime_panel} if thor_runtime_panel is not None else {}),
            **({"panel_output": counterpart_panel} if counterpart_panel is not None else {}),
            **({"panel_output": relationship_wall_panel} if relationship_wall_panel is not None else {}),
            **({"panel_output": boundary_gate_panel} if boundary_gate_panel is not None else {}),
            **({"panel_output": temporal_context_panel} if temporal_context_panel is not None else {}),
            **({"panel_output": trajectory_panel} if trajectory_panel is not None else {}),
            **({"panel_output": calibration_overlay_panel} if calibration_overlay_panel is not None else {}),
            **({"panel_output": weekly_objective_panel} if weekly_objective_panel is not None else {}),
            **({"panel_output": unknowns_confidence_panel} if unknowns_confidence_panel is not None else {}),
            **({"panel_output": persistence_writeback_panel} if persistence_writeback_panel is not None else {}),
            **({"panel_output": final_run_receipt_panel} if final_run_receipt_panel is not None else {}),
            "requires_domain_parity_validation": True,
            "model_output_is_evidence": False,
            "mutates_authoritative_state": False,
        })
    missing_fields = [
        {"section_id": section["section_id"], "field_id": field["field_id"], "status": field["status"]}
        for section in sections for field in section["field_audit"]
        if field["status"] == "UNKNOWN"
    ]
    ids = [x["section_id"] for x in sections]
    if len(ids) != 28 or ids != source["required_sections"] or len(set(ids)) != 28:
        raise RuntimeError(ERROR + ": FAIL_GE2_DASH_CONTRACT_015")
    counts = {status: sum(s["status"] == status for s in sections) for status in ("PARTIAL", "UNKNOWN", "NO_OP", "NOT_APPLICABLE")}
    return {
        "ok": True,
        "schema": SCHEMA,
        "source_schema": SOURCE_SCHEMA,
        "source_ref": "GE_Dashboard_Schema.json",
        "source_project": "Learning Thor",
        "source_capability": "CAP-214",
        "source_kind": "dashboard_output",
        "dashboard_evidence_prohibited": True,
        "evidence_eligible": False,
        "audit_unit": "LT-AUDIT-MIG-214",
        "relation_id": relation_id,
        "scope": "RELATION_SCOPED_READ_ONLY" if relation_id else "UNBOUND_CATALOG_ONLY",
        "source_status": "EXPLICIT / CONTRACT-RECOVERED",
        "live_wall_tracker_report": build_live_wall_tracker_report(
            relation_id=relation_id, relational_state=relational_state,
        ),
        "formal_eod_master_wall_report": build_formal_eod_master_wall_report(
            relation_id=relation_id, relational_state=relational_state,
        ),
        "historical_wall_report": build_historical_wall_report(
            relation_id=relation_id, relational_state=relational_state,
        ),
        "historical_live_comparison_report": build_historical_live_comparison_report(
            relation_id=relation_id, relational_state=relational_state,
        ),
        "prediction_register_report": build_prediction_register_report(
            relation_id=relation_id, relational_state=relational_state,
        ),
        "calibration_audit_report": build_calibration_audit_report(
            relation_id=relation_id, relational_state=relational_state,
        ),
        "repair_regression_report": build_repair_regression_report(
            relation_id=relation_id, relational_state=relational_state,
        ),
        "evidence_provenance_inspector": build_evidence_provenance_inspector(
            relation_id=relation_id, relational_state=relational_state,
        ),
        "sections": sections,
        "section_count": len(sections),
        "section_status_counts": counts,
        "field_by_field_audit": {
            "performed": True, "missing_fields": missing_fields,
            "unverified_count": len(missing_fields),
        },
        "contract_audit": {
            "structural_parity": True,
            "field_by_field_completeness": False,  # domain fields are PARTIAL/UNKNOWN, not fully validated
            "domain_parity_verified": False,
            "full_run_passed": False,
            "silent_omission": "FAIL_GE2_DASH_CONTRACT_015",
            "prose_only_substitution_allowed": False,
            "feature_sections_derived_from_registry": True,
            "missing_data_states": list(source["field_contract"]["missing_data_render_as"]),
            "reason_not_fully_passed": "CAP-215..237 panel-level domain parity and native run/writeback receipts not verified",
        },
        "authority": {
            "output_source_tier": "TIER3 / MODEL-DERIVED",
            "dashboard_creates_source_evidence": False,
            "dashboard_mutates_live_or_master_wall": False,
            "dashboard_mutates_consent_or_gates": False,
            "dashboard_infers_counterpart_internal_state": False,
            "dashboard_promotes_profile": False,
            "dashboard_runs_analytics_or_writeback": False,
        },
    }
