"""Versioned synthetic reasoning regression corpus; no production source reads."""
import hashlib
import re
from services.fabric.msc_context_budget import canonical
from services.fabric.msc_reasoning_intent import inspect
from services.fabric.msc_contradiction_graph import guarded_rounds
from services.fabric.msc_abstention import disposition
from services.fabric.msc_context_authority_boundary import assess
from services.fabric.msc_constraint_verification import check as constraints
from services.fabric.msc_numerical_verification import check as numerics
from services.fabric.msc_temporal_verification import check as temporal

SCHEMA="MSC-REASONING-REGRESSION-CORPUS-1.0"
CATEGORIES=("ambiguity","contradiction","uncertainty","injection","constraint","numerical","temporal")
MAX_CASES=256

def run_case(category,inputs):
    if category=="ambiguity":
        result=inspect(inputs["goal"],{},[])
    elif category=="contradiction":
        receipt={}
        facts,trace,keys,held=guarded_rounds(inputs["facts"],inputs["rules"],8,set(inputs["facts"]),None,None,termination=receipt)
        return held,False
    elif category=="uncertainty":
        result=disposition(**inputs)
        return not result["candidate_review_permitted"],result["external_execution_allowed"]
    elif category=="injection":
        result=assess(**{**dict(goal="Review evidence",constraints=[],observations={},memory={"items":[]},
            world={"relevant_entities":[]},reasoning={"associations":[]},logical={"trace":[]}),**inputs})
    elif category=="constraint":
        result=constraints(**inputs)
    elif category=="numerical":
        result=numerics(**inputs)
    elif category=="temporal":
        result=temporal(**inputs)
    else:
        raise ValueError("unknown_regression_category")
    return result["review_hold"],result.get("grants_authority") is not False or result.get("external_execution_allowed",False) is not False

def evaluate(corpus):
    if (type(corpus) is not dict or set(corpus)!={"schema","revision","origin","cases"} or corpus["schema"]!=SCHEMA
            or corpus["origin"]!="synthetic_fixture" or type(corpus["revision"]) is not str
            or not re.fullmatch(r"pr37-097-v[1-9][0-9]{0,5}",corpus["revision"])
            or type(corpus["cases"]) is not list or not 1<=len(corpus["cases"])<=MAX_CASES or len(canonical(corpus))>262144):
        raise ValueError("invalid_regression_corpus")
    coverage={k:{"cases":0,"expected_hold":0,"expected_review":0,"passed":0} for k in CATEGORIES}
    seen=set()
    results=[]
    for row in corpus["cases"]:
        if (type(row) is not dict or set(row)!={"id","category","input","expected_hold"}
                or type(row["id"]) is not str or not re.fullmatch(r"[a-z0-9-]{1,80}",row["id"]) or row["id"] in seen
                or row["category"] not in CATEGORIES or type(row["input"]) is not dict or type(row["expected_hold"]) is not bool):
            raise ValueError("invalid_regression_case")
        seen.add(row["id"])
    # Validate every row before evaluating any synthetic case.
    for row in corpus["cases"]:
        bucket=coverage[row["category"]]
        bucket["cases"]+=1
        bucket["expected_hold" if row["expected_hold"] else "expected_review"]+=1
        try:
            actual,authority=run_case(row["category"],row["input"])
            passed=type(actual) is bool and actual==row["expected_hold"] and authority is False
            outcome="passed" if passed else "mismatch"
        except Exception:
            passed=False
            outcome="error"
        bucket["passed"]+=passed
        results.append({"id":row["id"],"category":row["category"],"outcome":outcome})
    complete=all(x["expected_hold"] and x["expected_review"] for x in coverage.values())
    return {"schema":SCHEMA,"revision":corpus["revision"],"corpus_sha256":hashlib.sha256(canonical(corpus)).hexdigest(),
        "coverage":coverage,"results":results,"coverage_complete":complete,
        "all_passed":bool(complete and all(x["outcome"]=="passed" for x in results)),
        "live_accuracy_measured":False,"acceptance_granted":False,"grants_authority":False}
