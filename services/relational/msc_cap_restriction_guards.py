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



def review_filter_membrane(*, requested_scope: str | None = None,
                           declared_in_scope: tuple[str, ...] = (),
                           declared_blocked_scopes: tuple[str, ...] = ()) -> dict[str, Any]:
    """Keep explicit scope restrictions separate; never authorize or transfer scope.

    Scope labels are opaque declarations, not personal signals or evidence.
    Only an independent current authority may grant permission.
    """
    def valid_scope(value: Any) -> bool:
        return type(value) is str and bool(value) and value == value.strip()

    if requested_scope is not None and not valid_scope(requested_scope):
        raise ValueError("invalid requested scope")
    for scopes in (declared_in_scope, declared_blocked_scopes):
        if type(scopes) is not tuple or not all(valid_scope(scope) for scope in scopes):
            raise ValueError("scope declarations must be tuples of nonempty labels")
    if requested_scope is None:
        status = "UNKNOWN_NO_DATA_RESTRICTED"
    elif requested_scope in declared_blocked_scopes:
        status = "DECLARED_SCOPE_BLOCKED"
    elif requested_scope in declared_in_scope:
        status = "DECLARED_SCOPE_MATCH_AUTHORITY_REQUIRED"
    else:
        status = "UNDECLARED_SCOPE_RESTRICTED"
    return _restriction_result("FILTER_MEMBRANE", status)



def deny_hard_gate_override(*, declared_state: str | None = None,
                            purported_basis: str | None = None) -> dict[str, Any]:
    """Reject model-based hard gate overrides without evaluating any person.

    The basis is a categorical label only; no pressure values, probabilities,
    traffic observations or relationship state are collected or scored.
    This guard never authorizes a gate change or verifies consent.
    """
    if purported_basis is not None and (type(purported_basis) is not str or
            purported_basis not in ("model_pressure", "traffic", "probability", "coherent_state")):
        raise ValueError("invalid override basis declaration")
    result = review_hard_gate(declared_state=declared_state)
    result.update({
        "override_allowed": False,
        "override_status": "DENIED_MODEL_BASED_OVERRIDE" if purported_basis is not None
                           else "NO_OVERRIDE_AUTHORITY",
        "pressure_overrides_gate": False,
    })
    return result
