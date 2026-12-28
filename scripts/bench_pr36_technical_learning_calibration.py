"""Versioned synthetic learning policy/calibration comparison. No live inputs."""
import json
from services.fabric import msc_technical_learning_review as learn

FIXTURE_VERSION="pr36-technical-learning-policy-fixture-v1"
# Correctness labels are synthetic test expectations, not learned or personal traits.
SAMPLES=((0.1,False),(0.3,False),(0.45,True),(0.6,False),(0.7,True),(0.8,True),(0.95,True))

def run():
    baseline=learn.calibration(SAMPLES)
    # Fixed alternative synthetic scores demonstrate the comparison contract.
    alternative=learn.calibration(tuple((min(1,s+0.05),label) for s,label in SAMPLES))
    def error(result):
        total=sum(b["count"] for b in result["bins"])
        return sum(b["count"]*abs(b["mean_confidence"]-b["accuracy"]) for b in result["bins"] if b["count"])/total
    old=error(baseline)
    new=error(alternative)
    return {"fixture_version":FIXTURE_VERSION,"synthetic":True,"baseline":baseline,"candidate":alternative,
        "calibration_error_baseline":old,"calibration_error_candidate":new,"calibration_error_delta":new-old,
        "config_comparisons":[learn.evaluate("review_batch_limit",5,8),learn.evaluate("review_timeout",10,20)],
        "production_drift_measured":False,"native_effect_applied":False}

if __name__=="__main__":
    print(json.dumps(run(),indent=2,sort_keys=True))
