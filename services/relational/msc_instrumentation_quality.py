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
