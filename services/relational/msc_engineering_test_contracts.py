"""Read-only, non-personal engineering test declaration contracts.

No personal events, relationship scoring, inferred intent or consent.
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
