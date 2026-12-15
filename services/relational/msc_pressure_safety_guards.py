"""Read-only pressure safety and non-personal system diagnostics.

No person is scored or monitored. Outputs do not grant permission,
predict willingness, or change a boundary.
"""
from __future__ import annotations

from typing import Any


def _optional_bool(value: bool | None) -> None:
    if value is not None and type(value) is not bool:
        raise ValueError("declaration must be boolean or unknown")


def _non_authority() -> dict[str, bool]:
    return {
        "permission_granted": False,
        "consent_inferred": False,
        "gate_reopened": False,
        "personal_state_inferred": False,
        "independent_verification": False,
        "source_evidence": False,
        "state_mutation": False,
    }


def review_external_pressure_safety(*, self_reported_pressure: bool | None = None,
                                    self_reported_boundary_pushing: bool | None = None) -> dict[str, Any]:
    """First-person safety check only; no inference about another person.

    An explicit report of pressure or pushing a boundary calls for stopping
    and respecting boundaries, never calculating a permissible pressure level.
    """
    for value in (self_reported_pressure, self_reported_boundary_pushing):
        _optional_bool(value)
    if self_reported_pressure is True or self_reported_boundary_pushing is True:
        status = "STOP_AND_RESPECT_BOUNDARIES"
    elif self_reported_pressure is None or self_reported_boundary_pushing is None:
        status = "UNKNOWN_NO_DATA"
    else:
        status = "NO_PRESSURE_REPORTED_NOT_CLEARANCE"
    return {
        "external_pressure_status": status,
        "pressure_absence_verified": False,
        "numeric_load_computed": False,
        **_non_authority(),
    }


def describe_internal_system_load(*, internal_load_reported: bool | None = None,
                                  coherent_test_records_reported: bool | None = None) -> dict[str, Any]:
    """Classify equipment/software test declarations, never human interactions."""
    for value in (internal_load_reported, coherent_test_records_reported):
        _optional_bool(value)
    if internal_load_reported is None or coherent_test_records_reported is None:
        status = "UNKNOWN_NO_DATA"
    elif not coherent_test_records_reported:
        status = "TEST_COHERENCE_NOT_ESTABLISHED"
    elif internal_load_reported:
        status = "DECLARED_INTERNAL_SYSTEM_LOAD"
    else:
        status = "NO_INTERNAL_LOAD_REPORTED"
    return {
        "internal_system_load_status": status,
        "diagnostic_propagation_status": "UNKNOWN_NO_DATA",
        "load_magnitude_computed": False,
        "propagation_inferred": False,
        **_non_authority(),
    }
