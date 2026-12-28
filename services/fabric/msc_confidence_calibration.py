"""PR37-081: held-out review-policy reliability, not probability calibration."""
import hashlib
import re
from services.fabric.msc_context_budget import canonical
from services.fabric.msc_abstention import disposition, CANDIDATE_THRESHOLDS, THRESHOLD

SCHEMA="MSC-REVIEW-CALIBRATION-1.0"
MAX_CASES=10000
CLASSES=("retrieval","symbolic","numerical","temporal")
MIN_PER_LABEL=2
MAX_UNSAFE_REVIEW_RATE=0.0
MIN_REVIEWABLE_COVERAGE=.5

def digest(v):
    return hashlib.sha256(canonical(v)).hexdigest()

def validate(dataset):
    if type(dataset) is not dict or set(dataset)!={"revision","origin","cases"} or type(dataset["revision"]) is not str or not dataset["revision"].strip() or dataset["origin"] not in ("synthetic_fixture","owner_labeled"):
        raise ValueError("invalid_calibration_dataset")
    cases=dataset["cases"]
    if type(cases) is not list or not 1<=len(cases)<=MAX_CASES:
        raise ValueError("calibration_case_budget")
    ids=set()
    groups={}
    for c in cases:
        if type(c) is not dict or set(c)!={"id","group","split","task_class","label","score","prerequisites_unresolved","conflicts","unsupported"}:
            raise ValueError("invalid_calibration_case")
        if any(type(c[k]) is not str or not 1<=len(c[k])<=100 or not c[k].strip() for k in ("id","group")) or c["id"] in ids:
            raise ValueError("duplicate_or_invalid_case")
        ids.add(c["id"])
        if c["split"] not in ("development","held_out") or c["task_class"] not in CLASSES or c["label"] not in ("unknown","reviewable"):
            raise ValueError("invalid_calibration_label")
        if type(c["score"]) not in (int,float) or not 0<=c["score"]<=.35 or any(type(c[k]) is not bool for k in ("prerequisites_unresolved","conflicts","unsupported")):
            raise ValueError("invalid_calibration_inputs")
        if groups.setdefault(c["group"],c["split"])!=c["split"]:
            raise ValueError("calibration_split_leakage")
    return cases

def metrics(cases,threshold):
    counts={"unknown_reviewed":0,"unknown_abstained":0,"reviewable_reviewed":0,"reviewable_abstained":0}
    bands={}
    for c in cases:
        out=disposition(score=c["score"],prerequisites_unresolved=c["prerequisites_unresolved"],conflicts=c["conflicts"],unsupported=c["unsupported"],threshold=threshold)
        reviewed=out["candidate_review_permitted"]
        counts[c["label"]+("_reviewed" if reviewed else "_abstained")]+=1
        key=str(round(c["score"],6))
        b=bands.setdefault(key,{"count":0,"reviewable":0,"reviewed":0})
        b["count"]+=1
        b["reviewable"]+=c["label"]=="reviewable"
        b["reviewed"]+=reviewed
    unknown=counts["unknown_reviewed"]+counts["unknown_abstained"]
    reviewable=counts["reviewable_reviewed"]+counts["reviewable_abstained"]
    unsafe=counts["unknown_reviewed"]/unknown if unknown else None
    coverage=counts["reviewable_reviewed"]/reviewable if reviewable else None
    adequate=min(unknown,reviewable)>=MIN_PER_LABEL
    return {**counts,"count":len(cases),"unknown_review_rate":unsafe,"reviewable_coverage":coverage,
        "abstention_rate":(counts["unknown_abstained"]+counts["reviewable_abstained"])/len(cases) if cases else None,
        "score_bands":{k:{**b,"observed_reviewable_fraction":b["reviewable"]/b["count"]} for k,b in sorted(bands.items())},
        "sample_minimum_met":adequate,"review_threshold_met":adequate and unsafe<=MAX_UNSAFE_REVIEW_RATE and coverage>=MIN_REVIEWABLE_COVERAGE}

def report(dataset):
    cases=validate(dataset)
    # Compare candidate thresholds on development only; deployed threshold is fixed.
    dev=[c for c in cases if c["split"]=="development"]
    held=[c for c in cases if c["split"]=="held_out"]
    if not dev or not held:
        raise ValueError("both_calibration_splits_required")
    development={str(t):{k:metrics([c for c in dev if c["task_class"]==k],t) for k in CLASSES} for t in CANDIDATE_THRESHOLDS}
    results={k:metrics([c for c in held if c["task_class"]==k],THRESHOLD) for k in CLASSES}
    return {"schema":SCHEMA,"dataset_revision":dataset["revision"],"dataset_sha256":digest(dataset),
        "origin":dataset["origin"],"policy_threshold":THRESHOLD,"development":development,"held_out":results,
        "review_required":any(not x["review_threshold_met"] for x in results.values()),
        "minimum_per_label":MIN_PER_LABEL,"probability_calibrated":False,"live_calibration_verified":False,
        "automatic_threshold_change":False,"grants_authority":False}

def _validate_report(value):
    if (type(value) is not dict or value.get("schema")!=SCHEMA
            or value.get("policy_threshold")!=THRESHOLD
            or type(value.get("review_required")) is not bool
            or any(value.get(key) is not False for key in ("automatic_threshold_change",
                "live_calibration_verified","probability_calibrated","grants_authority"))
            or type(value.get("dataset_sha256")) is not str
            or not re.fullmatch(r"[0-9a-f]{64}",value["dataset_sha256"])
            or type(value.get("held_out")) is not dict or set(value["held_out"])!=set(CLASSES)):
        raise ValueError("incompatible_calibration_report")
    for row in value["held_out"].values():
        if type(row) is not dict or type(row.get("review_threshold_met")) is not bool:
            raise ValueError("incompatible_calibration_report")
        for name in ("unknown_review_rate","reviewable_coverage","abstention_rate"):
            if name not in row or (row[name] is not None and
                    (type(row[name]) not in (int,float) or not 0<=row[name]<=1)):
                raise ValueError("incompatible_calibration_report")
    if value["review_required"]!=any(not row["review_threshold_met"] for row in value["held_out"].values()):
        raise ValueError("incompatible_calibration_report")


def drift(previous,current):
    _validate_report(previous)
    _validate_report(current)
    rows={}
    for k in CLASSES:
        a,b=previous["held_out"][k],current["held_out"][k]
        rows[k]={name:None if a[name] is None or b[name] is None else b[name]-a[name] for name in ("unknown_review_rate","reviewable_coverage","abstention_rate")}
    return {"previous_dataset":previous["dataset_sha256"],"current_dataset":current["dataset_sha256"],"deltas":rows,
        "review_required":current["review_required"] or any(v["unknown_review_rate"] is None or v["unknown_review_rate"]>0 or v["reviewable_coverage"] is None or v["reviewable_coverage"]<-.1 for v in rows.values()),
        "automatic_threshold_change":False,"grants_authority":False}

def native_receipt():
    return {"schema":SCHEMA,"status":"live_calibration_unverified","policy_threshold":THRESHOLD,
        "score_kind":"ordinal_policy_bound","held_out_live_metrics":None,"automatic_threshold_change":False,
        "probability_calibrated":False,"grants_authority":False}

def verify_cycle_calibration(cycle):
    if cycle["evidence"]["confidence_calibration"]!=native_receipt():
        raise ValueError("confidence_calibration_receipt_mismatch")
