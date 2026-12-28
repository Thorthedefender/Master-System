"""PR37-013: distinguish reported observations, declarations and hypotheses.

The native cycle persists this envelope in its existing result JSON. A local
receipt or a rule firing does not prove a real-world claim or grant authority.
"""
from __future__ import annotations

import json

SCHEMA = "MSC-COGNITIVE-EVIDENCE-1.0"
SAFETY_KEYS = frozenset({"requires_human_approval", "may_execute",
                         "external_execution_performed", "execution_enabled"})


def _canonical(value):
    try:
        return json.dumps(value,sort_keys=True,separators=(",",":"),allow_nan=False)
    except (TypeError,ValueError,OverflowError):
        raise ValueError("invalid_evidence_value") from None


def _snapshot(value):
    # Evidence is immutable with respect to subsequent producer mutations,
    # and only ordinary finite serializable values can enter its JSON record.
    return json.loads(_canonical(value))


def evidence_envelope(observations, runtime_facts, logical):
    reported=[{"key":k,"value":_snapshot(v),"kind":"reported_observation","verified":False}
              for k,v in observations.items()]
    declarations=[{"key":k,"value":_snapshot(v),"kind":"runtime_declaration","verified_external_fact":False}
                  for k,v in runtime_facts.items()]
    hypotheses=[]
    for row in logical.get("trace",[]):
        for k,v in row.get("proposed",row.get("derived",{})).items():
            value=_snapshot(v)
            contested=(k in row.get("held",{}) or k in SAFETY_KEYS or
                       (k in observations and _canonical(value)!=_canonical(observations[k])) or
                       (k in runtime_facts and _canonical(value)!=_canonical(runtime_facts[k])))
            hypotheses.append({"key":k,"value":value,"kind":"rule_hypothesis",
                               "rule_id":row.get("rule_id"),"round":row.get("round"),
                               "status":"contested" if contested else "candidate","verified":False})
    return {"schema":SCHEMA,"observations":reported,"declarations":declarations,
            "hypotheses":hypotheses,"automatic_promotion":False,"grants_authority":False}
