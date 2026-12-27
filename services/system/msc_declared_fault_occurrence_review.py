"""Manual, read-only aggregation of explicitly supplied local fault declarations.

This is not incident identity, causal attribution, notification, suppression,
escalation or repair. No store, network, scheduler, worker or active runtime.
"""
from __future__ import annotations

from collections import Counter
import hashlib
import json
import sys

from services.system.msc_local_fault_router import route_local_fault

SCHEMA="MSC-DECLARED-FAULT-OCCURRENCE-REVIEW-1.0"
MAX_REPORTS=512
MAX_INPUT_BYTES=128*1024


def _base():
    return {"schema":SCHEMA,"scope":"declared_local_subsystem_and_fault_kind_only",
            "incident_identity_verified":False,"project_scope_verified":False,
            "notifications_sent":False,"escalation_performed":False,
            "authoritative_write_performed":False,"grants_authority":False}


def _held(reason):
    return {**_base(),"status":"held","reason":reason,"groups":[],
            "declared_report_count":None,"unclassified_report_count":None}


def _unique(pairs):
    out={}
    for key,value in pairs:
        if key in out:
            raise ValueError("duplicate_field")
        out[key]=value
    return out


def review_declarations(reports):
    """Count a bounded manual sample; never combine unclassified allegations."""
    if type(reports) is not list or len(reports)>MAX_REPORTS:
        return _held("invalid_or_over_budget_report_list")
    groups={}
    unknown=0
    for raw in reports:
        if type(raw) is not dict or len(raw) not in (3,4) or any(type(k) is not str or type(v) is not str
                                        for k,v in raw.items()):
            return _held("invalid_declaration")
        try:
            report=route_local_fault(raw)
        except ValueError:
            return _held("invalid_declaration")
        if report["routing_disposition"]!="LOCAL_CANDIDATE_ONLY":
            unknown+=1
            continue
        key=(report["subsystem"],report["fault_kind"])
        item=groups.setdefault(key,{"reproduction":Counter(),"impact":Counter()})
        item["reproduction"][report["reproduction_claim"]]+=1
        item["impact"][report["impact_review"]["declared_impact"]]+=1
    rows=[]
    for key,item in sorted(groups.items()):
        canonical=json.dumps([SCHEMA,*key],separators=(",",":"),ensure_ascii=True).encode("ascii")
        rows.append({"subsystem":key[0],"fault_kind":key[1],
                     "declared_category_fingerprint":hashlib.sha256(canonical).hexdigest(),
                     "occurrence_count":sum(item["reproduction"].values()),
                     "reproduction_counts":dict(sorted(item["reproduction"].items())),
                     "declared_impact_counts":dict(sorted(item["impact"].items()))})
    return {**_base(),"status":"reviewed_declared_sample","groups":rows,
            "declared_report_count":len(reports),"unclassified_report_count":unknown}


def review_json(raw):
    if type(raw) is not bytes or not 1<=len(raw)<=MAX_INPUT_BYTES:
        return _held("invalid_or_over_budget_input")
    try:
        value=json.loads(raw,object_pairs_hook=_unique)
    except (ValueError,UnicodeError,RecursionError):
        return _held("invalid_json")
    return review_declarations(value)


def main(*,stdin=None,stdout=None):
    """Only a bounded, explicitly supplied stdin sample; output is redacted JSON."""
    stdin=sys.stdin.buffer if stdin is None else stdin
    stdout=sys.stdout if stdout is None else stdout
    try:
        result=review_json(stdin.read(MAX_INPUT_BYTES+1))
    except (OSError,ValueError,TypeError):
        result=_held("input_unavailable")
    print(json.dumps(result,sort_keys=True,separators=(",",":")),file=stdout)
    return 0 if result["status"]=="reviewed_declared_sample" else 2


if __name__=="__main__":
    if len(sys.argv)!=1:
        print("Usage: python -m services.system.msc_declared_fault_occurrence_review < declared-sample.json",file=sys.stderr)
        raise SystemExit(2)
    raise SystemExit(main())
