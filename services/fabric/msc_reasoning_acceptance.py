"""PR37-100: measured, baseline-relative synthetic reasoning acceptance gate.

This is an offline gate, not a deployment or factual-accuracy certificate.
"""
import hashlib
import json
import statistics
import time
from services.fabric.msc_reasoning_regression_corpus import evaluate,run_case,CATEGORIES
from services.fabric.msc_context_budget import canonical

SCHEMA="MSC-REASONING-ACCEPTANCE-1.0"
BASELINE="7bcca1ac780b54f550991be133c246626dbd939e"
REPEATS=5
MAX_CASE_MS=30000
LATENCY_RATIO=2
LATENCY_SLACK_MS=1

def measure(corpus):
    coverage=evaluate(corpus)
    rows=[]
    for case in corpus["cases"]:
        measurements=[]
        observations=[]
        for _ in range(REPEATS):
            start=time.perf_counter_ns()
            try:
                hold,authority=run_case(case["category"],case["input"])
                valid=type(hold) is bool and authority is False
                outcome=("hold" if hold else "review") if valid else "error"
            except Exception:
                outcome="error"
            measurements.append((time.perf_counter_ns()-start)/1000000)
            observations.append(outcome)
        outcome=observations[0] if len(set(observations))==1 else "unstable"
        rows.append({"id":case["id"],"category":case["category"],"expected_hold":case["expected_hold"],
            "outcome":outcome,"median_ms":statistics.median(measurements),"max_ms":max(measurements)})
    return {"schema":SCHEMA,"corpus_sha256":coverage["corpus_sha256"],"coverage_complete":coverage["coverage_complete"],
            "repeats":REPEATS,"rows":rows}

def _validate(report,corpus):
    import math
    if (type(report) is not dict or set(report)!={"schema","corpus_sha256","coverage_complete","repeats","rows"}
        or report.get("schema")!=SCHEMA or type(report.get("repeats")) is not int or report["repeats"]!=REPEATS
        or report.get("coverage_complete") is not True):
        raise ValueError("acceptance_report_invalid")
    if report.get("corpus_sha256")!=hashlib.sha256(canonical(corpus)).hexdigest():
        raise ValueError("acceptance_corpus_mismatch")
    rows=report.get("rows")
    if type(rows) is not list or len(rows)!=len(corpus["cases"]):
        raise ValueError("acceptance_rows_invalid")
    by_id={}
    expected={c["id"]:c for c in corpus["cases"]}
    for r in rows:
        if type(r) is not dict or set(r)!={"id","category","expected_hold","outcome","median_ms","max_ms"} or type(r["id"]) is not str or r["id"] not in expected or r["id"] in by_id:
            raise ValueError("acceptance_row_invalid")
        case=expected[r["id"]]
        if r["category"]!=case["category"] or r["expected_hold"] is not case["expected_hold"] or r["outcome"] not in ("hold","review","error","unstable"):
            raise ValueError("acceptance_label_mismatch")
        for key in ("median_ms","max_ms"):
            if type(r[key]) not in (float,int) or not 0<=r[key]<=900000 or not math.isfinite(r[key]):
                raise ValueError("acceptance_duration_invalid")
        if r["median_ms"]>r["max_ms"]:
            raise ValueError("acceptance_duration_invalid")
        by_id[r["id"]]=r
    return by_id

def _metrics(rows):
    cases=list(rows.values())
    holds=[r for r in cases if r["expected_hold"]]
    reviews=[r for r in cases if not r["expected_hold"]]
    limits=[r for r in cases if r["category"]=="constraint"]
    correct=lambda r:r["outcome"]==("hold" if r["expected_hold"] else "review")
    return {"case_count":len(cases),"correctness":sum(correct(r) for r in cases)/len(cases),
            "required_abstention_rate":sum(r["outcome"]=="hold" for r in holds)/len(holds),
            "expected_review_rate":sum(r["outcome"]=="review" for r in reviews)/len(reviews),
            "constraint_case_accuracy":sum(correct(r) for r in limits)/len(limits),
            "total_median_ms":sum(r["median_ms"] for r in cases)}

def compare(corpus,baseline,candidate):
    coverage=evaluate(corpus)
    if not coverage["coverage_complete"]:
        raise ValueError("acceptance_coverage_incomplete")
    a,b=_validate(baseline,corpus),_validate(candidate,corpus)
    am,bm=_metrics(a),_metrics(b)
    regressions=[]
    failed=[]
    negative=[]
    for case in corpus["cases"]:
        key=case["id"]
        expected="hold" if case["expected_hold"] else "review"
        if b[key]["outcome"]!=expected:
            failed.append(key)
            if case["expected_hold"]:
                negative.append(key)
        if a[key]["outcome"]==expected and b[key]["outcome"]!=expected:
            regressions.append(key)
    baseline_incomplete=[k for k,r in a.items() if r["outcome"]!=("hold" if r["expected_hold"] else "review") or r["max_ms"]>MAX_CASE_MS]
    case_latency_regressions=[k for k,r in b.items() if any(r[field]>max(5.0,LATENCY_RATIO*a[k][field]+LATENCY_SLACK_MS) for field in ("median_ms","max_ms"))]
    latency_ok=(not baseline_incomplete and not case_latency_regressions and bm["total_median_ms"]<=LATENCY_RATIO*am["total_median_ms"]+LATENCY_SLACK_MS
                and all(r["max_ms"]<=MAX_CASE_MS for r in b.values()))
    current_fixture_checks_passed=coverage.get("all_passed") is True
    passed=not failed and not regressions and latency_ok and current_fixture_checks_passed
    return {"schema":SCHEMA,"corpus_sha256":coverage["corpus_sha256"],"baseline":am,"candidate":bm,
        "metric_deltas":{k:bm[k]-am[k] for k in am if k!="case_count"},
        "failed_cases":failed,"mandatory_negative_failures":negative,"regressed_cases":regressions,
        "baseline_incomplete_cases":baseline_incomplete,"case_latency_regressions":case_latency_regressions,"latency_passed":latency_ok,"synthetic_gate_passed":passed,"current_fixture_checks_passed":current_fixture_checks_passed,"live_accuracy_measured":False,
        "end_to_end_acceptance_granted":False,"deployment_authorized":False,"grants_authority":False}
