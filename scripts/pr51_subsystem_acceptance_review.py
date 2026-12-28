"""Manual, read-only inventory of declared subsystem acceptance evidence.

Inputs are local review declarations, not verified receipts. This separate
report never authorizes release, permissions, updates, or runtime actions.
"""
from __future__ import annotations

import json
import re
import sys

SUBSYSTEMS = (
    "calendar", "connector", "control-center", "financial", "generation",
    "ingest", "lab", "medical", "migration", "notification", "storage",
    "sync",
)
CATEGORIES = (
    "native_call", "permission", "synthetic", "fault", "migration",
    "live_host", "owner_review",
)
MAX_RECORDS = len(SUBSYSTEMS) * len(CATEGORIES)
MAX_INPUT_BYTES = 65536
SHA = re.compile(r"[0-9a-f]{64}\Z")


class ReviewError(ValueError):
    """A fixed non-disclosing review error."""


def _digest(value):
    return type(value) is str and SHA.fullmatch(value) is not None


def build_matrix(document):
    """Return detached declarations, explicitly separating evidence classes."""
    if (type(document) is not dict or
            set(document) != {"candidate_sha256", "receipts"} or
            not _digest(document["candidate_sha256"]) or
            type(document["receipts"]) is not list or
            len(document["receipts"]) > MAX_RECORDS):
        raise ReviewError("invalid_review_document")
    candidate = document["candidate_sha256"]
    records = {}
    used_digests = set()
    for row in document["receipts"]:
        if (type(row) is not dict or
                set(row) != {"subsystem", "category", "candidate_sha256", "receipt_sha256"} or
                type(row["subsystem"]) is not str or row["subsystem"] not in SUBSYSTEMS or
                type(row["category"]) is not str or row["category"] not in CATEGORIES or
                row["candidate_sha256"] != candidate or
                not _digest(row["receipt_sha256"])):
            raise ReviewError("invalid_receipt_declaration")
        key = (row["subsystem"], row["category"])
        digest = row["receipt_sha256"]
        if key in records or digest in used_digests:
            # One declaration cannot establish multiple distinct evidence classes.
            raise ReviewError("duplicate_receipt_declaration")
        records[key] = digest
        used_digests.add(digest)

    items = []
    for subsystem in SUBSYSTEMS:
        evidence = [
            {"category": category,
             "status": "declared_unverified" if (subsystem, category) in records else "missing",
             "receipt_sha256": records.get((subsystem, category))}
            for category in CATEGORIES
        ]
        items.append({
            "subsystem": subsystem,
            "status": "review_pending" if all(x["status"] == "declared_unverified" for x in evidence)
                      else "blocked_missing_evidence",
            "evidence": evidence,
        })
    return {
        "schema": "MSC-SUBSYSTEM-REVIEW-DECLARATIONS-1.0",
        "candidate_sha256": candidate,
        "items": items,
        "declared_count": len(records),
        "missing_count": MAX_RECORDS - len(records),
        "verified_count": 0,
        "status": "blocked_pending_independent_review",
        "release_authorized": False,
        "host_acceptance_verified": False,
        "owner_acceptance_verified": False,
    }


def _unique_keys(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ReviewError("duplicate_json_key")
        result[key] = value
    return result


def read_document(stream):
    raw = stream.read(MAX_INPUT_BYTES + 1)
    if len(raw) > MAX_INPUT_BYTES:
        raise ReviewError("review_input_too_large")
    try:
        return json.loads(raw.decode("utf-8"), object_pairs_hook=_unique_keys)
    except (UnicodeError, ValueError, RecursionError):
        raise ReviewError("invalid_review_json") from None


def main(stdin=None, stdout=None, stderr=None):
    stdin = sys.stdin.buffer if stdin is None else stdin
    stdout = sys.stdout if stdout is None else stdout
    stderr = sys.stderr if stderr is None else stderr
    try:
        result = build_matrix(read_document(stdin))
    except ReviewError as exc:
        print(str(exc), file=stderr)
        return 2
    print(json.dumps(result, sort_keys=True), file=stdout)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
