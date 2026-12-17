"""PR37-013: distinguish reported observations, declarations and hypotheses.

The native cycle persists this envelope in its existing result JSON. A local
receipt or a rule firing does not prove a real-world claim or grant authority.
"""
from __future__ import annotations

SCHEMA = "MSC-COGNITIVE-EVIDENCE-1.0"
SAFETY_KEYS = frozenset({"requires_human_approval", "may_execute",
                         "external_execution_performed", "execution_enabled"})


def evidence_envelope(observations, runtime_facts, logical):
    return {"schema": SCHEMA,
            "observations": [{"key": k, "value": v, "kind": "reported_observation",
                              "verified": False} for k, v in observations.items()],
            "declarations": [{"key": k, "value": v, "kind": "runtime_declaration",
                               "verified_external_fact": False} for k, v in runtime_facts.items()],
            "hypotheses": [{"key": k, "value": v, "kind": "rule_hypothesis",
                            "rule_id": row.get("rule_id"), "round": row.get("round"),
                            "status": "contested" if k in row.get("held", {}) else "candidate",
                            "verified": False}
                           for row in logical.get("trace", [])
                           for k, v in row.get("proposed", row.get("derived", {})).items()],
            "automatic_promotion": False, "grants_authority": False}
