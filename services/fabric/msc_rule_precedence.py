"""PR37-075: deterministic ordering is not authorization to choose a winner."""
import hashlib
from services.fabric.msc_context_budget import canonical

SCHEMA="MSC-RULE-PRECEDENCE-1.0"

def digest(value):
    return hashlib.sha256(canonical(value)).hexdigest()

def ordered_rules(rules):
    if type(rules) is not list or len(rules)>1000:
        raise ValueError("rule_precedence_budget")
    ids=set()
    for r in rules:
        if type(r.get("rule_id")) is not str or not r["rule_id"] or r["rule_id"] in ids or type(r.get("priority")) is not int:
            raise ValueError("invalid_rule_precedence_identity")
        ids.add(r["rule_id"])
    return sorted(rules,key=lambda r:(-r["priority"],r["rule_id"]))

def receipt(trace,contested,held):
    rows=[]
    for key in sorted(set(contested)):
        candidates=[{"rule_id":r["rule_id"],"round":r["round"],"priority":r["priority"],
                     "value_sha256":digest(r["proposed"][key])}
                    for r in trace if key in r["proposed"]]
        candidates.sort(key=lambda r:(r["round"],-r["priority"],r["rule_id"]))
        rows.append({"key":key,"proposals":candidates,"status":"held_conflict","winner":None})
    result={"schema":SCHEMA,"ordering":"priority_descending_then_rule_id",
            "priority_confers_authority":False,"conflicts":rows,"all_derivations_held":held,
            "automatic_winner":None,"grants_authority":False}
    if len(canonical(result))>262144:
        raise ValueError("rule_precedence_receipt_budget")
    return result
