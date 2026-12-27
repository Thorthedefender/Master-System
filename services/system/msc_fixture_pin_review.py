"""Fixed historical fixture pin verification and non-mutating change review."""
from __future__ import annotations

import argparse
import hashlib
import json
import re

SCHEMA = "MSC-FIXTURE-PIN-REVIEW-1.0"
MAX_SCHEMA_BYTES = 65536


def fingerprint(raw):
    if type(raw) is not bytes or not 0 < len(raw) <= MAX_SCHEMA_BYTES:
        raise ValueError("invalid_fixture_bytes")
    return {"sha256": hashlib.sha256(raw).hexdigest(),
            "git_blob": hashlib.sha1(b"blob "+str(len(raw)).encode("ascii")+b"\0"+raw).hexdigest()}


def verify_pin(raw, *, sha256, git_blob):
    # Both reviewed pins are required; no replacement is inferred from content.
    if (type(sha256) is not str or not re.fullmatch("[0-9a-f]{64}", sha256)
            or type(git_blob) is not str or not re.fullmatch("[0-9a-f]{40}", git_blob)
            or fingerprint(raw) != {"sha256": sha256, "git_blob": git_blob}):
        raise ValueError("historical_fixture_schema_pin_mismatch")
    return raw


def review_change(old_raw, *, old_sha256, old_git_blob, candidate_raw):
    """Show exact old/new byte pins for review, without writing or approving."""
    verify_pin(old_raw, sha256=old_sha256, git_blob=old_git_blob)
    previous = fingerprint(old_raw)
    candidate = fingerprint(candidate_raw)
    return {"schema": SCHEMA, "status": "change_requires_review" if old_raw != candidate_raw else "unchanged",
            "previous": previous, "candidate": candidate,
            "pin_updated": False, "owner_approval_verified": False,
            "fixture_execution_authorized": False}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.parse_args(argv)  # No arbitrary fixture path or repin input.
    from services.system import msc_historical_migration_fixture as historical
    try:
        raw = historical._ddl().encode("utf-8")
        report = {"schema": SCHEMA, "status": "pinned_fixture_verified",
                  "reviewed": fingerprint(raw), "pin_updated": False,
                  "fixture_execution_authorized": False, "owner_approval_verified": False}
    except (OSError, UnicodeError, ValueError):
        report = {"schema": SCHEMA, "status": "held", "reason": "fixture_pin_not_verified",
                  "pin_updated": False, "fixture_execution_authorized": False}
    print(json.dumps(report, sort_keys=True, separators=(",", ":")))
    return 0 if report["status"] == "pinned_fixture_verified" else 2


if __name__ == "__main__":
    raise SystemExit(main())
