"""PR37-070: bounded opposing rule search over the actual native rule projection.

Opposition is a candidate counterexample, never external factual proof.
Unfired rules are examined against the final frozen facts without executing them.
"""
import hashlib
from services.fabric.msc_context_budget import canonical

SCHEMA="MSC-COUNTEREXAMPLE-SEARCH-1.0"
MAX_RULES=1000
MAX_CHECKS=32000
MAX_OPPOSITIONS=128
MAX_BYTES=131072

def digest(value):
    return hashlib.sha256(canonical(value)).hexdigest()

def search(rules,facts,compare):
    if type(rules) is not list or len(rules)>MAX_RULES:
        raise ValueError("counterexample_rule_budget")
    retained=[]
    examined=0
    checks=0
    omitted=0
    for rule in rules:
        if not rule["enabled"]:
            continue
        examined+=1
        for key,value in rule["then"].items():
            if key not in facts or facts[key] is None or value is None or canonical(value)==canonical(facts[key]):
                continue
            conditions=[]
            for condition in rule["when"]:
                checks+=1
                if checks>MAX_CHECKS:
                    raise ValueError("counterexample_condition_budget")
                name=condition["fact"]
                present=name in facts and facts[name] is not None
                actual=facts.get(name)
                op,expected=condition["op"],condition.get("value")
                try:
                    passed=present and (canonical(actual)==canonical(expected) if op=="eq" else
                        canonical(actual)!=canonical(expected) if op=="neq" else
                        type(expected) is list and any(canonical(actual)==canonical(v) for v in expected) if op=="in" else
                        compare(actual,op,expected))
                except (ValueError,TypeError,OverflowError):
                    passed=False
                conditions.append({"fact":name,"present":present,"passed":bool(passed),
                                   "actual_sha256":digest(actual) if present else None})
            applicable=bool(conditions) and all(x["passed"] for x in conditions)
            if not applicable:
                continue
            row={"key":key,"rule_id":rule["rule_id"],"opposing_value":value,"opposing_value_sha256":digest(value),
                 "retained_value_sha256":digest(facts[key]),"premises":conditions,
                 "status":"applicable_opposing_rule_candidate","externally_verified":False}
            if len(retained)>=MAX_OPPOSITIONS or len(canonical(retained+[row]))>MAX_BYTES:
                omitted+=1
            else:
                retained.append(row)
    return {"schema":SCHEMA,"rules_examined":examined,"condition_checks":checks,
            "opposing_rules":retained,"omitted_opposing_rules":omitted,
            "opposition_found":bool(retained or omitted),"scan_complete":not omitted,
            "rule_projection_sha256":digest(rules),"facts_sha256":digest(facts),
            "external_lookup_dispatched":False,"factual_counterexample_verified":False,"grants_authority":False}

def disposition(receipt,graph,logical):
    native=receipt if type(receipt) is dict else {}
    bound=(native.get("schema")==SCHEMA and native.get("rule_projection_sha256")==logical["rule_set_projection"].get("sha256")
           and native.get("facts_sha256")==digest(logical["facts"]))
    # Graph already retains all competing typed values in the admitted context.
    groups=[{"address":x["address"],"claim_ids":[v["claim_id"] for v in x["candidates"]]}
            for x in graph["disagreements"]]
    return {"schema":SCHEMA,"rule_search_bound":bound,"retained_conflicts":groups,
            "opposing_rules":native.get("opposing_rules",[]) if bound else [],
            "omitted_opposing_rules":native.get("omitted_opposing_rules",0) if bound else 0,
            "review_hold":not bound or bool(groups) or native.get("opposition_found") is not False or native.get("scan_complete") is not True,
            "external_lookup_dispatched":False,"absence_proves_truth":False,"grants_authority":False}
