"""Manual fixed-source dependency inventory; never install, build or activate."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import re

SCHEMA = "MSC-PR51-DEPENDENCY-REVIEW-1.0"
_ROOT = Path(__file__).resolve().parents[1]
_SOURCES = {
    "connector": ("services/connector/requirements.txt", "f598f2845888d5d7036462f35d8c888b22e417fb7d43c369f952ac5891ebacb7"),
    "ingest": ("services/ingest/requirements.txt", "0f2fa75810aa29aeba0416b7cbd46ebfb76af32bfe11e8dce5bede96311c91fb"),
}
_MAX_BYTES = 16384
_MAX_ROWS = 128
_EXACT = re.compile(r"([A-Za-z0-9][A-Za-z0-9._-]*)==([0-9]+(?:\.[0-9]+)*)(?:\s+--hash=sha256:[a-f0-9]{64})?\Z")
_RANGE = re.compile(r"([A-Za-z0-9][A-Za-z0-9._-]*)(?:[<>]=?[0-9]+(?:\.[0-9]+)*)(?:,[<>]=?[0-9]+(?:\.[0-9]+)*)*\Z")


def _read_source(lane):
    path, _ = _SOURCES[lane]
    with (_ROOT / path).open("rb") as handle:
        return handle.read(_MAX_BYTES + 1)


def _declarations(raw):
    # Deliberately only the narrow, simple declaration forms in this review.
    # Not a package resolver or PEP 508 parser; all other syntax is held.
    if type(raw) is not bytes or not 1 <= len(raw) <= _MAX_BYTES:
        return None
    try:
        lines = [line.strip() for line in raw.decode("ascii").splitlines()
                 if line.strip() and not line.lstrip().startswith("#")]
    except UnicodeError:
        return None
    if not 1 <= len(lines) <= _MAX_ROWS:
        return None
    seen = set()
    counts = {"version_ranges": 0, "exact_without_artifact_hash": 0,
              "exact_with_declared_hash": 0}
    for line in lines:
        match = _EXACT.fullmatch(line)
        ranged = _RANGE.fullmatch(line)
        if not (match or ranged):
            return None
        name = re.sub(r"[-_.]+", "-", (match or ranged).group(1).lower())
        if name in seen:
            return None
        seen.add(name)
        if ranged:
            counts["version_ranges"] += 1
        elif "--hash=" in line:
            counts["exact_with_declared_hash"] += 1
        else:
            counts["exact_without_artifact_hash"] += 1
    return counts


def dependency_review():
    rows = []
    for lane, (_, expected) in _SOURCES.items():
        row = {"lane": lane, "source_review_pin_matched": False,
               "declarations": None, "status": "held", "reason": "source_unavailable"}
        try:
            raw = _read_source(lane)
        except OSError:
            rows.append(row)
            continue
        if type(raw) is not bytes or len(raw) > _MAX_BYTES or hashlib.sha256(raw).hexdigest() != expected:
            row["reason"] = "source_review_pin_mismatch"
        else:
            row["source_review_pin_matched"] = True
            counts = _declarations(raw)
            row["declarations"] = counts
            row["reason"] = ("unsupported_declaration" if counts is None else
                             "mutable_version_range" if counts["version_ranges"] else
                             "artifact_hash_not_declared" if counts["exact_without_artifact_hash"] else
                             "artifact_identity_and_provenance_unverified")
        rows.append(row)
    return {"schema": SCHEMA, "status": "held", "scope": "fixed_reviewed_source_declarations",
            "lanes": rows, "candidate_artifact_verified": False,
            "transitive_lock_verified": False, "image_provenance_verified": False,
            "owner_approved_dependency_identity": False, "installation_performed": False,
            "activation_authorized": False}


def main(argv=None):
    argparse.ArgumentParser(description=__doc__).parse_args(argv)
    print(json.dumps(dependency_review(), sort_keys=True))
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
