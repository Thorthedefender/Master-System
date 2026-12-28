"""CAP-296: explicit, self-directed troubleshooting checklist; no state writes."""
from __future__ import annotations

from typing import Any

SCHEMA = "MSC-GROWTH-TRACE-MODE-1.0"
ERROR = "MSC-GROWTH-TRACE-MODE-296"
STEPS = ("identify", "instrument", "trace", "isolate", "repair", "retest", "document")
STATUSES = frozenset({"pending", "complete", "blocked", "unknown"})
MAX_RECORDS = 64


def project_trace_mode(*, requested: bool, steps: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    """Render caller-declared task progress; never infer completion or prescribe action."""
    if type(requested) is not bool:
        raise ValueError(ERROR + ": explicit boolean request required")
    if steps is None:
        steps = []
    if not isinstance(steps, list) or len(steps) > MAX_RECORDS:
        raise ValueError(ERROR + ": bounded step list required")
    if not requested and steps:
        raise ValueError(ERROR + ": steps require explicit request")
    observed: dict[str, set[str]] = {}
    for item in steps:
        if not isinstance(item, dict) or set(item) != {"step", "status"}:
            raise ValueError(ERROR + ": only declared checklist fields accepted")
        step, status = item["step"], item["status"]
        if not isinstance(step, str) or step not in STEPS:
            raise ValueError(ERROR + ": unknown step")
        if not isinstance(status, str) or status not in STATUSES:
            raise ValueError(ERROR + ": unknown status")
        observed.setdefault(step, set()).add(status)
    rows = []
    if requested:
        for step in STEPS:
            declared = sorted(observed.get(step, set()))
            status = "conflicting" if len(declared) > 1 else (declared[0] if declared else "unknown")
            rows.append({"step": step, "status": status, "declared_statuses": declared})
    return {
        "schema": SCHEMA,
        "status": ("NOT_REQUESTED" if not requested else
                   "DECLARED_CHECKLIST" if observed else "UNKNOWN_NO_DATA"),
        "steps": rows,
        "scope": "self_directed_technical_troubleshooting",
        "source_authority": "caller_declared_only",
        "completion_independently_verified": False,
        "evidence_authority": False,
        "relationship_state_authority": False,
        "persisted": False,
    }
