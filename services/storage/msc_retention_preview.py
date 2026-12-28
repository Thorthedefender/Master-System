"""Manual metadata-only retention review. No store access, selection or removal."""
from __future__ import annotations

import hashlib
import json
import re
import sys

SCHEMA = "MSC-RETENTION-METADATA-PREVIEW-1.0"
MAX_INPUT = 32768
MAX_ROWS = 64
MAX_EPOCH = 2**53 - 1
_SHA = re.compile(r"[0-9a-f]{64}\Z")
_POLICY = {"scope_sha256", "review_epoch", "minimum_age_seconds"}
_ROW = {"scope_sha256", "record_sha256", "provenance_sha256", "retired_epoch", "hold_state"}
_REQUEST = {"policy", "records", "expected_policy_sha256", "expected_records_sha256"}

def _sha(value):
    return type(value) is str and _SHA.fullmatch(value) is not None

def _epoch(value):
    return type(value) is int and 0 <= value <= MAX_EPOCH

def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True, allow_nan=False).encode("ascii")).hexdigest()

def _report(status, reason, counts=None):
    return {"schema": SCHEMA, "status": status, "reason": reason,
            "metadata_counts": counts, "selection": None,
            "owner_policy_verified": False, "source_provenance_verified": False,
            "hold_clearance_verified": False, "deletion_authorized": False,
            "archival_authorized": False, "writes_performed": False}

def preview(request):
    """Evaluate supplied pinned declarations, never infer eligibility from age alone.

    Exact metadata comparison is not proof of authority, provenance or real hold
    clearance. A missing or unknown declaration holds the whole review. The
    response supplies aggregate counts only, not an actionable deletion list.
    """
    if (type(request) is not dict or set(request) != _REQUEST
            or not _sha(request["expected_policy_sha256"])
            or not _sha(request["expected_records_sha256"])):
        return _report("held", "invalid_review_input")
    policy, records = request["policy"], request["records"]
    if (type(policy) is not dict or set(policy) != _POLICY
            or not _sha(policy["scope_sha256"])
            or not _epoch(policy["review_epoch"])
            or not _epoch(policy["minimum_age_seconds"])
            or not 0 < policy["minimum_age_seconds"] <= policy["review_epoch"]):
        return _report("held", "invalid_policy_metadata")
    if type(records) is not list or not 1 <= len(records) <= MAX_ROWS:
        return _report("held", "invalid_record_inventory")
    seen = set()
    for row in records:
        if (type(row) is not dict or set(row) != _ROW
                or not all(_sha(row[k]) for k in ("scope_sha256", "record_sha256", "provenance_sha256"))
                or not _epoch(row["retired_epoch"])
                or row["retired_epoch"] > policy["review_epoch"]
                or type(row["hold_state"]) is not str
                or row["hold_state"] not in ("clear", "held", "unknown")):
            return _report("held", "invalid_record_metadata")
        if row["scope_sha256"] != policy["scope_sha256"]:
            return _report("held", "scope_mismatch")
        if row["record_sha256"] in seen:
            return _report("held", "duplicate_record")
        seen.add(row["record_sha256"])
    if digest(policy) != request["expected_policy_sha256"] or digest(records) != request["expected_records_sha256"]:
        return _report("held", "review_pin_mismatch")
    if any(row["hold_state"] == "unknown" for row in records):
        return _report("held", "unknown_hold")
    cutoff = policy["review_epoch"] - policy["minimum_age_seconds"]
    counts = {"reviewed": len(records), "declared_held": 0, "too_recent": 0, "declared_rule_match": 0}
    for row in records:
        if row["hold_state"] == "held":
            counts["declared_held"] += 1
        elif row["retired_epoch"] > cutoff:
            counts["too_recent"] += 1
        else:
            counts["declared_rule_match"] += 1
    return _report("review_only", "metadata_compared_no_removal_authority", counts)

def _unique(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate_key")
        result[key] = value
    return result

def main():
    try:
        data = sys.stdin.buffer.read(MAX_INPUT + 1)
        if not 1 <= len(data) <= MAX_INPUT:
            raise ValueError("invalid_input_size")
        report = preview(json.loads(data, object_pairs_hook=_unique))
    except (ValueError, UnicodeError, RecursionError, OSError):
        report = _report("held", "invalid_review_input")
    print(json.dumps(report, sort_keys=True, separators=(",", ":")))
    return 0 if report["status"] == "review_only" else 2

if __name__ == "__main__":
    raise SystemExit(main())
