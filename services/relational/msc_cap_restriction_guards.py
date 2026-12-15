"""Restrictive, read-only cap taxonomy guards.

No caller declaration grants consent, opens a gate, or verifies native authority.
These guards only preserve restrictions and require independent current authority.
"""
from __future__ import annotations

from typing import Any


def _restriction_result(cap_type: str, status: str) -> dict[str, Any]:
    return {
        "cap_type": cap_type,
        "restriction_status": status,
        "permission_granted": False,
        "consent_inferred": False,
        "native_authority_verified": False,
        "gate_reopened": False,
        "source_evidence": False,
        "state_mutation": False,
    }


def review_hard_gate(*, declared_state: str | None = None) -> dict[str, Any]:
    """Preserve a closed hard gate; never infer permission from any declaration."""
    if declared_state is not None and (type(declared_state) is not str or
            declared_state not in ("closed", "open", "conditional")):
        raise ValueError("invalid gate state declaration")
    if declared_state == "closed":
        status = "DECLARED_HARD_GATE_CLOSED"
    elif declared_state is None:
        status = "UNKNOWN_NO_DATA_RESTRICTED"
    else:
        status = "INDEPENDENT_AUTHORITY_REQUIRED"
    return _restriction_result("HARD_GATE", status)



def review_conditional_cap(*, declared_state: str | None = None,
                           prerequisites_satisfied: bool | None = None) -> dict[str, Any]:
    """Preserve restrictions; a caller's prerequisite declaration is not permission.

    No personal conditions are evaluated. Current authorization must come
    from an independent authority, never this diagnostic.
    """
    if declared_state is not None and (type(declared_state) is not str or
            declared_state not in ("closed", "open", "conditional")):
        raise ValueError("invalid gate state declaration")
    if prerequisites_satisfied is not None and type(prerequisites_satisfied) is not bool:
        raise ValueError("prerequisite declaration must be boolean or unknown")
    if declared_state == "closed":
        status = "DECLARED_CONDITIONAL_CAP_CLOSED"
    elif prerequisites_satisfied is False:
        status = "DECLARED_PREREQUISITES_UNMET_RESTRICTED"
    elif declared_state is None or prerequisites_satisfied is None:
        status = "UNKNOWN_NO_DATA_RESTRICTED"
    else:
        status = "INDEPENDENT_AUTHORITY_REQUIRED"
    return _restriction_result("CONDITIONAL_CAP", status)
