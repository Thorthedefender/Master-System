"""Versioned review floor; no manifest, environment or API threshold overrides.

Changes require an owner-approved reviewed repository configuration revision,
a new policy version, and regression evidence. Never mutate prior receipts.
"""
from dataclasses import dataclass
from math import isfinite


@dataclass(frozen=True)
class ThresholdPolicy:
    version: str
    auto_stage_min_score: float

    def __post_init__(self):
        if not isinstance(self.version, str) or not self.version.strip():
            raise ValueError("policy version is required")
        score = self.auto_stage_min_score
        if isinstance(score, bool) or not isinstance(score, (int, float)) or not isfinite(score) or not 0 <= score <= 1:
            raise ValueError("invalid automatic staging score floor")

    def receipt(self):
        return {"version": self.version, "auto_stage_min_score": self.auto_stage_min_score,
                "score_kind": "heuristic_not_calibrated_probability",
                "can_override_mandatory_review": False}


# Existing deterministic auto-stage branches score at least 0.70.
# Raising or lowering this floor requires owner authorization and a new version.
ACTIVE_POLICY = ThresholdPolicy("MSC-INGEST-THRESHOLD-POLICY-1.0", 0.70)


def apply_threshold(disposition, score, policy=ACTIVE_POLICY):
    """Only demote an automatic candidate; never promote a protected lane."""
    if disposition != "AUTO_STAGE":
        return disposition, False
    if isinstance(score, bool) or not isinstance(score, (int, float)) or not isfinite(score) or not 0 <= score <= 1:
        return "REVIEW_REQUIRED", True
    if score < policy.auto_stage_min_score:
        return "REVIEW_REQUIRED", True
    return disposition, False
