"""TX314: offline, pinned behavioral parallel-run campaign review.

Run only on owner-controlled local capture files. No command execution, source
access, native writes, alias registration, or acceptance authorization.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
from pathlib import Path

from services.migrations.msc_interactive_workflow_trace_assessment import (
    assess_interactive_workflow_traces,
)
from services.migrations.msc_historical_command_miss_assessment import (
    assess_historical_command_misses,
)

PLAN_SCHEMA = "MSC-PR33-PARALLEL-RUN-PLAN-1.0"
EVIDENCE_SCHEMA = "MSC-PR33-PARALLEL-RUN-EVIDENCE-1.0"
_SHA = re.compile(r"[0-9a-f]{64}")
_COMMIT = re.compile(r"[0-9a-f]{40}")
_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,95}")
CAPABILITIES = {f"CAP-{i:03d}" for i in range(1, 484)}
PAT = {f"PAT-{i:03d}" for i in range(1, 121)}
TRIGGERS = {"SHORTHAND": "USER_EXPLICIT",
            "CONTEXT_REUSE": "CONTEXTUAL_CONTINUATION",
            "ENGINE_CHAIN": "AUTOMATIC_CHAIN"}
MAX_FIXTURES = 2000
MAX_CAPTURE_BYTES = 128 * 1024 * 1024


def _shape(value, keys, description):
    if not isinstance(value, dict) or set(value) != set(keys):
        raise ValueError("invalid " + description)


def _digest(value, pattern=_SHA):
    if not isinstance(value, str) or not pattern.fullmatch(value):
        raise ValueError("invalid digest or build commit")
    return value


def _identifier(value):
    if not isinstance(value, str) or not _ID.fullmatch(value):
        raise ValueError("invalid fixture identifier")
    return value


def _ids(values, allowed, *, required=False):
    if (not isinstance(values, list) or (required and not values)
            or len(values) > len(allowed)
            or any(not isinstance(v, str) or v not in allowed for v in values)
            or len(set(values)) != len(values)):
        raise ValueError("invalid or duplicate declared coverage identifiers")
    return set(values)


def _capture_match(root, ref, expected):
    """Check bytes on a quiescent local staging tree, not capture authenticity."""
    if (not isinstance(ref, str) or len(ref) > 512 or "\\" in ref
            or any(ord(c) < 32 for c in ref)
            or any(part in {"", ".", ".."} for part in ref.split("/"))):
        return False
    parts = ref.split("/")
    path = root.joinpath(*parts)
    if any(root.joinpath(*parts[:i]).is_symlink() for i in range(1, len(parts)+1)):
        return False
    try:
        if not path.is_file() or root not in path.resolve(strict=True).parents:
            return False
        before = path.stat()
        if before.st_size > MAX_CAPTURE_BYTES:
            return False
        identity = lambda s: (s.st_dev, s.st_ino, s.st_size, s.st_mtime_ns, s.st_ctime_ns)
        digest = hashlib.sha256()
        with path.open("rb") as handle:
            if identity(os.fstat(handle.fileno())) != identity(before):
                return False
            total = 0
            for chunk in iter(lambda: handle.read(1024*1024), b""):
                total += len(chunk)
                if total > MAX_CAPTURE_BYTES:
                    return False
                digest.update(chunk)
            if identity(os.fstat(handle.fileno())) != identity(before):
                return False
        return identity(path.stat()) == identity(before) and digest.hexdigest() == expected
    except (OSError, ValueError):
        return False


def review_parallel_run(*, plan, evidence, capture_root, expected_build_commit,
                        expected_source_lock_sha256):
    """Compare an independently supplied fixture plan with paired capture claims.

    Exact byte matches establish file integrity only; reviewers still need to
    establish capture origin, step mapping, source semantics and owner approval.
    """
    build = _digest(expected_build_commit, _COMMIT)
    lock = _digest(expected_source_lock_sha256)
    root = Path(capture_root)
    if root.is_symlink() or not root.is_dir():
        raise ValueError("existing non-symlink capture directory required")
    root = root.resolve(strict=True)
    _shape(plan, ("schema", "project_id", "source_build_id", "destination_build_commit",
                  "source_lock_sha256", "fixtures"), "campaign plan")
    _shape(evidence, ("schema", "project_id", "source_lock_sha256", "pairs",
                      "command_misses"), "campaign evidence")
    if (plan["schema"] != PLAN_SCHEMA or evidence["schema"] != EVIDENCE_SCHEMA
            or plan["project_id"] != "Learning Thor" or evidence["project_id"] != "Learning Thor"
            or plan["destination_build_commit"] != build
            or plan["source_lock_sha256"] != lock or evidence["source_lock_sha256"] != lock):
        raise ValueError("campaign project, schema, build or inventory lock mismatch")
    source_build = plan["source_build_id"]
    if not isinstance(source_build, str) or not source_build.strip() or len(source_build) > 256:
        raise ValueError("explicit source build identity required")
    rows, pairs = plan["fixtures"], evidence["pairs"]
    if (not isinstance(rows, list) or not 0 < len(rows) <= MAX_FIXTURES
            or not isinstance(pairs, list) or len(pairs) > MAX_FIXTURES):
        raise ValueError("bounded nonempty fixture plan and bounded pair list required")
    fixtures = {}
    for row in rows:
        _shape(row, ("fixture_id", "fixture_input_sha256", "behavior",
                     "capability_ids", "pat_ids"), "planned fixture")
        key = _identifier(row["fixture_id"])
        if key in fixtures or row["behavior"] not in TRIGGERS:
            raise ValueError("duplicate fixture or unknown behavior")
        _digest(row["fixture_input_sha256"])
        caps = _ids(row["capability_ids"], CAPABILITIES, required=True)
        pat = _ids(row["pat_ids"], PAT)
        fixtures[key] = (row, caps, pat)
    supplied = {}
    for pair in pairs:
        _shape(pair, ("fixture_id", "source_trace", "destination_trace"), "trace pair")
        key = _identifier(pair["fixture_id"])
        if key not in fixtures or key in supplied:
            raise ValueError("unexpected or duplicate trace pair")
        supplied[key] = pair
    reports, gaps = [], []
    mapped_caps, matched_caps, mapped_pat, matched_pat = set(), set(), set(), set()
    for key, (row, caps, pat) in sorted(fixtures.items()):
        mapped_caps.update(caps)
        mapped_pat.update(pat)
        pair = supplied.get(key)
        issues = []
        comparison = None
        captures_match = False
        if pair is None or pair["source_trace"] is None or pair["destination_trace"] is None:
            issues.append("MISSING_PAIRED_CAPTURE")
        else:
            left, right = pair["source_trace"], pair["destination_trace"]
            review = assess_interactive_workflow_traces(source_trace=left, destination_trace=right)
            if (left["project_id"] != "Learning Thor" or left["fixture_id"] != key
                    or left["fixture_input_sha256"] != row["fixture_input_sha256"]
                    or left["build_id"] != source_build or right["build_id"] != build):
                raise ValueError("paired trace does not match pinned fixture or builds")
            captures_match = (
                left["capture_ref"] != right["capture_ref"]
                and _capture_match(root, left["capture_ref"], left["capture_sha256"])
                and _capture_match(root, right["capture_ref"], right["capture_sha256"])
            )
            if not captures_match:
                issues.append("CAPTURE_BYTES_NOT_VERIFIED")
            comparison = review["comparison"]
            if not comparison["all_supplied_step_metadata_matches"]:
                issues.append("TRACE_METADATA_DIFFERS_OR_INCOMPLETE")
            if not any(step["trigger_mode"] == TRIGGERS[row["behavior"]] for step in left["steps"]):
                issues.append("PLANNED_TRIGGER_NOT_OBSERVED")
            if captures_match and (comparison["source_only_step_keys"]
                    or comparison["source_automatic_or_contextual_steps_replaced_by_manual"]
                    or any(item["different_fields"] for item in comparison["shared_steps"])):
                gaps.append({"fixture_id": key, "kind": "TRACE_DIFFERENCE_REVIEW",
                             "source_capture_sha256": left["capture_sha256"],
                             "destination_capture_sha256": right["capture_sha256"],
                             "disposition": "NEXT_INDEPENDENT_SWEEP_REVIEW_ONLY"})
        if not issues:
            matched_caps.update(caps)
            matched_pat.update(pat)
        reports.append({"fixture_id": key, "behavior": row["behavior"], "issues": issues,
                        "capture_bytes_match": captures_match,
                        "mapped_capability_ids": sorted(caps), "mapped_pat_ids": sorted(pat)})
    misses = evidence["command_misses"]
    command_report = None
    if misses is not None:
        command_report = assess_historical_command_misses(manifest=misses)
        if command_report["project_id"] != "Learning Thor" or command_report["destination_build"] != build:
            raise ValueError("command observation scope or build mismatch")
        for observation in command_report["observations"]:
            if observation["reported_outcome"] == "UNRECOGNIZED":
                gaps.append({"observation_id": observation["observation_id"],
                             "kind": "COMMAND_MISS_REVIEW",
                             "observation_sha256": observation["observation_sha256"],
                             "classification": observation["status"],
                             "disposition": "NEXT_INDEPENDENT_SWEEP_REVIEW_ONLY"})
    def family_counts(ids):
        return {"audit_1": sum(int(x[4:]) <= 261 for x in ids),
                "sweep_02_new": sum(262 <= int(x[4:]) <= 340 for x in ids),
                "sweep_03_new": sum(341 <= int(x[4:]) <= 483 for x in ids)}
    return {
        "schema": "MSC-PR33-PARALLEL-RUN-REVIEW-1.0", "transaction": 314,
        "destination_build_commit": build, "source_lock_sha256": lock,
        "source_build_id": source_build,
        "planned_fixture_count": len(fixtures),
        "matching_fixture_count": sum(not r["issues"] for r in reports),
        "all_planned_fixture_metadata_and_capture_bytes_match": all(not r["issues"] for r in reports),
        "planned_capability_mappings_by_original_number_range": family_counts(mapped_caps),
        "matching_fixture_capability_mappings_by_original_number_range": family_counts(matched_caps),
        "unmapped_capability_ids": sorted(CAPABILITIES - mapped_caps),
        "unmapped_pat_ids": sorted(PAT - mapped_pat),
        "matching_fixture_pat_mapping_count": len(matched_pat),
        "planned_behavior_kinds": sorted({r["behavior"] for r in reports}),
        "command_observations_supplied": command_report is not None,
        "command_observation_count": command_report["supplied_observation_count"] if command_report else None,
        "next_sweep_review_candidates": gaps,
        "fixtures": reports,
        "capture_origin_authenticated": False, "source_semantics_verified": False,
        "native_receipts_independently_verified": False,
        "exhaustive_behavioral_coverage_verified": False,
        "behavioral_acceptance_granted": False, "release_authorized": False,
        "runtime_execution_performed": False, "registry_mutated": False,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--plan", type=Path, required=True)
    parser.add_argument("--evidence", type=Path, required=True)
    parser.add_argument("--capture-root", required=True)
    parser.add_argument("--build-commit", required=True)
    parser.add_argument("--source-lock-sha256", required=True)
    args = parser.parse_args()
    try:
        report = review_parallel_run(
            plan=json.loads(args.plan.read_text(encoding="utf-8")),
            evidence=json.loads(args.evidence.read_text(encoding="utf-8")),
            capture_root=args.capture_root, expected_build_commit=args.build_commit,
            expected_source_lock_sha256=args.source_lock_sha256)
    except (OSError, ValueError, TypeError) as exc:
        parser.error(str(exc))
    print(json.dumps(report, indent=2, sort_keys=True))
    return 0 if (report["all_planned_fixture_metadata_and_capture_bytes_match"]
                 and not report["next_sweep_review_candidates"]) else 1


if __name__ == "__main__":
    raise SystemExit(main())
