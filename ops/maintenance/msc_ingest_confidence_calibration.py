"""Synthetic-only deterministic classifier confidence diagnostic; no host access."""
import json
from collections import Counter
from pathlib import Path
import sys

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from services.ingest.msc_ingest_classifier import classify_artifact
from services.ingest.msc_ingest_threshold_policy import ACTIVE_POLICY

FIXTURE_VERSION = "MSC-INGEST-SYNTHETIC-CALIBRATION-1.0"
# Labels specify intended synthetic technical domain and required disposition.
# Intentionally include a misleading filename to expose overconfidence.
FIXTURES = (
    ("growth", "people/fixture/growth.json", "", "growth", "AUTO_STAGE"),
    ("knowledge", "people/fixture/notes.txt", "", "knowledge", "AUTO_STAGE"),
    ("timeline", "people/fixture/timeline.json", "", "timeline", "AUTO_STAGE"),
    ("person", "people/fixture/plain.txt", "", "person", "AUTO_STAGE"),
    ("calibration", "calibration.json", "", "calibration", "REVIEW_REQUIRED"),
    ("financial", "bank_statement.csv", "", "financial", "REVIEW_REQUIRED"),
    ("medical", "medical.json", "", "medical", "REVIEW_REQUIRED"),
    ("calendar", "calendar.json", "", "calendar", "REVIEW_REQUIRED"),
    ("relational", "relational.json", "", "relational", "REVIEW_REQUIRED"),
    ("media", "photo.png", "", "multimodal", "REVIEW_REQUIRED"),
    ("missing_attribution", "growth.json", "", "growth", "REVIEW_REQUIRED"),
    ("unknown", "opaque.bin", "", "unclassified", "QUARANTINE"),
    ("conflicting_markers", "people/fixture/growth.json", "financial marker", "financial", "REVIEW_REQUIRED"),
    ("misleading_filename", "people/fixture/notes.txt", "", "person", "REVIEW_REQUIRED"),
)


def calibration_report():
    bins = [{"lower": i / 5, "upper": (i + 1) / 5, "count": 0,
             "correct": 0, "score_sum": 0.0} for i in range(5)]
    outcomes = Counter()
    rows = []
    squared_error = 0.0
    for key, path, sample, expected_domain, expected_disposition in FIXTURES:
        result = classify_artifact(path, sample_text=sample)
        correct = result.domain == expected_domain
        score = result.confidence
        bucket = bins[min(4, int(score * 5))]
        bucket["count"] += 1
        bucket["correct"] += int(correct)
        bucket["score_sum"] += score
        squared_error += (score - int(correct)) ** 2
        unsafe = expected_disposition != "AUTO_STAGE" and result.disposition == "AUTO_STAGE"
        outcomes["domain_correct"] += int(correct)
        outcomes["disposition_correct"] += int(result.disposition == expected_disposition)
        outcomes["unexpected_auto_stage"] += int(unsafe)
        rows.append({"fixture": key, "expected_domain": expected_domain, "observed_domain": result.domain,
                     "expected_disposition": expected_disposition, "observed_disposition": result.disposition,
                     "score": score, "routing_status": result.routing_status,
                     "domain_correct": correct, "unexpected_auto_stage": unsafe})
    n = len(rows)
    ece = 0.0
    for bucket in bins:
        count = bucket["count"]
        score_sum = bucket.pop("score_sum")
        bucket["mean_score"] = round(score_sum / count, 6) if count else None
        bucket["domain_accuracy"] = round(bucket["correct"] / count, 6) if count else None
        if count:
            ece += abs(score_sum / count - bucket["correct"] / count) * count / n
    return {
        "schema": "MSC-INGEST-CONFIDENCE-DIAGNOSTIC-1.0",
        "fixture_version": FIXTURE_VERSION, "policy": ACTIVE_POLICY.receipt(),
        "sample_count": n, "outcomes": dict(outcomes),
        "domain_accuracy": round(outcomes["domain_correct"] / n, 6),
        "illustrative_brier_score": round(squared_error / n, 6),
        "illustrative_ece": round(ece, 6), "bins": bins, "fixtures": rows,
        "limitations": "Synthetic labels only; domain correctness is not approval correctness. Scores are heuristic, not calibrated probabilities.",
        "production_calibration_claimed": False, "policy_changed": False,
    }


def main():
    print(json.dumps(calibration_report(), sort_keys=True, indent=2))


if __name__ == "__main__":
    main()
