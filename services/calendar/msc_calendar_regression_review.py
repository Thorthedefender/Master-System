"""Manual synthetic Calendar performance threshold review; no live decisions."""
from __future__ import annotations

from services.system.msc_manual_cli import DiagnosticArgumentParser
import hashlib
import json
import sqlite3

from services.calendar.msc_calendar_profile import (
    repeat_profile, reproducibility_manifest, _manifest_digest,
)

SCHEMA = "MSC-CALENDAR-REGRESSION-REVIEW-1.0"
METRICS = ("native_vm_steps", "native_select_count")
MAX_METRIC = 100_000_000

def policy_for(manifest_sha, relative_bps, max_steps, max_selects):
    """Exact comparison parameters, not evidence of owner approval."""
    if (type(manifest_sha) is not str or len(manifest_sha) != 64
            or any(c not in "0123456789abcdef" for c in manifest_sha)):
        raise ValueError("invalid_manifest_pin")
    for number, maximum in ((relative_bps, 20000), (max_steps, MAX_METRIC),
                            (max_selects, MAX_METRIC)):
        if type(number) is not int or not 1 <= number <= maximum:
            raise ValueError("invalid_threshold")
    return {"schema": SCHEMA, "manifest_sha256": manifest_sha,
            "relative_bps": relative_bps,
            "absolute_caps": dict(zip(METRICS, (max_steps, max_selects)))}

def digest(policy):
    return hashlib.sha256(json.dumps(policy, sort_keys=True, separators=(",", ":"),
                                     ensure_ascii=True).encode("ascii")).hexdigest()

def compare(policy, *, expected_policy_sha, events, limit, repeats):
    receipt = {"schema": SCHEMA, "status": "held", "reasons": [],
               "fixture_runs": 0, "owner_approval_verified": False,
               "live_host_verified": False, "activation_authorized": False}
    try:
        rebuilt = policy_for(policy["manifest_sha256"], policy["relative_bps"],
                            *(policy["absolute_caps"][m] for m in METRICS))
        if policy != rebuilt or digest(rebuilt) != expected_policy_sha:
            raise ValueError("policy_pin_mismatch")
        manifest = reproducibility_manifest(events, limit, repeats)
        if _manifest_digest(manifest) != policy["manifest_sha256"]:
            raise ValueError("manifest_pin_mismatch")
        if repeats < 2:
            raise ValueError("repeat_evidence_required")
    except (KeyError, TypeError, ValueError, OSError):
        receipt["reasons"] = ["invalid_or_unmatched_review_input"]
        return receipt, 2
    receipt["policy_sha256"] = expected_policy_sha
    try:
        result, code = repeat_profile(events, limit, repeats, policy["manifest_sha256"])
    except (ValueError, OSError, sqlite3.Error):
        receipt["reasons"] = ["fixture_measurement_unavailable"]
        return receipt, 2
    review = result.get("reproducibility", {})
    samples = review.get("per_run_stable_metrics", [])
    receipt["fixture_runs"] = review.get("fixture_runs", 0)
    if (code != 0 or result.get("status") != "comparable"
            or review.get("independent_pin_matched") is not True
            or review.get("stable_metrics_match") is not True
            or review.get("manifest_sha256") != policy["manifest_sha256"]
            or result.get("result_parity") is not True
            or len(samples) != repeats):
        receipt["reasons"] = ["fixture_evidence_not_comparable"]
        return receipt, 2
    try:
        verdicts = []
        for sample in samples:
            before, after = sample["baseline"], sample["candidate"]
            if (before["rows_returned"], before["ordered_id_sha256"]) != (
                    after["rows_returned"], after["ordered_id_sha256"]):
                raise ValueError("fixture_parity_failed")
            for key in METRICS:
                a, b = before[key], after[key]
                if any(type(n) is not int or not 1 <= n <= MAX_METRIC for n in (a, b)):
                    raise ValueError("invalid_metric")
                # Integer comparison avoids rounding and the hard cap is
                # independent of any relative improvement.
                verdicts.append({"metric": key, "baseline": a, "candidate": b,
                                 "absolute_pass": b <= policy["absolute_caps"][key],
                                 "relative_pass": b * 10000 <= a * policy["relative_bps"]})
    except (KeyError, TypeError, ValueError):
        receipt["reasons"] = ["fixture_evidence_invalid"]
        return receipt, 2
    receipt["metric_checks"] = verdicts
    for check in verdicts:
        for kind in ("absolute", "relative"):
            if not check[kind + "_pass"]:
                reason = check["metric"] + "_" + kind + "_limit"
                if reason not in receipt["reasons"]:
                    receipt["reasons"].append(reason)
    receipt["timing_is_host_limit"] = False
    if receipt["reasons"]:
        return receipt, 2
    receipt["status"] = "fixture_thresholds_met"
    return receipt, 0

def main(argv=None):
    parser = DiagnosticArgumentParser(prog="msc-calendar-regression-review", description=__doc__)
    parser.add_argument("--events", type=int, default=2400)
    parser.add_argument("--limit", type=int, default=200)
    parser.add_argument("--repeat", type=int, default=2)
    parser.add_argument("--manifest-sha256", required=True)
    parser.add_argument("--relative-bps", type=int, required=True)
    parser.add_argument("--max-steps", type=int, required=True)
    parser.add_argument("--max-selects", type=int, required=True)
    parser.add_argument("--expected-policy-sha256")
    args = parser.parse_args(argv)
    try:
        policy = policy_for(args.manifest_sha256, args.relative_bps,
                            args.max_steps, args.max_selects)
    except ValueError:
        parser.error("invalid_review_parameters")
    if args.expected_policy_sha256 is None:
        result, code = {"schema": SCHEMA, "status": "review_required",
                        "policy": policy, "policy_sha256": digest(policy),
                        "fixture_runs": 0, "owner_approval_verified": False}, 2
    else:
        result, code = compare(policy, expected_policy_sha=args.expected_policy_sha256,
                               events=args.events, limit=args.limit, repeats=args.repeat)
    print(json.dumps(result, sort_keys=True, separators=(",", ":")))
    return code

if __name__ == "__main__":
    raise SystemExit(main())
