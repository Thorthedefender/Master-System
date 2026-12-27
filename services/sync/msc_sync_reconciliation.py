"""Manual, non-selecting reconciliation of supplied synthetic revision metadata.

This is not a sync transport, authorization check, merge or write operation.
Only exact scoped metadata is compared; no payloads or stores are accessed.
"""
from __future__ import annotations

import json
import re
import sys

SCHEMA = "MSC-SYNC-RECONCILIATION-PREVIEW-1.0"
MAX_INPUT = 8192
MAX_REVISION = 2**53 - 1
_SHA = re.compile(r"[0-9a-f]{64}\Z")
FIELDS = {"scope_sha256", "record_sha256", "revision", "content_sha256"}
SIDE_FIELDS = FIELDS | {"parent_revision", "parent_content_sha256"}

def _sha(value):
    return type(value) is str and _SHA.fullmatch(value) is not None

def _rev(value):
    return type(value) is int and 0 <= value <= MAX_REVISION

def _valid(row, side=False):
    return (type(row) is dict and set(row) == (SIDE_FIELDS if side else FIELDS)
            and all(_sha(row[k]) for k in ("scope_sha256","record_sha256","content_sha256"))
            and _rev(row["revision"])
            and (not side or (_rev(row["parent_revision"]) and _sha(row["parent_content_sha256"]))))

def _receipt(status, reason, *, alternatives=None):
    report = {"schema": SCHEMA, "status": status, "reason": reason,
              "selected_side": None, "writes_performed": False,
              "resolution_authorized": False, "source_provenance_verified": False,
              "live_sync_verified": False}
    if alternatives is not None:
        report["alternatives"] = alternatives
    return report

def preview(request):
    """Require one exact common baseline and two bounded immediate descendants.

    Revision numbers alone never establish lineage, and matching metadata
    never proves authentic payloads or authority. No newer revision is chosen
    automatically. Cases beyond a direct common ancestor remain held.
    """
    if (type(request) is not dict or set(request) != {"baseline","local","incoming",
                                                    "expected_scope_sha256","expected_record_sha256"}
            or not _sha(request["expected_scope_sha256"])
            or not _sha(request["expected_record_sha256"])):
        return _receipt("held", "invalid_review_input")
    base, local, incoming = (request[k] for k in ("baseline","local","incoming"))
    if not _valid(base) or not _valid(local,True) or not _valid(incoming,True):
        return _receipt("held", "invalid_revision_metadata")
    for candidate in (base,local,incoming):
        if (candidate["scope_sha256"] != request["expected_scope_sha256"]
                or candidate["record_sha256"] != request["expected_record_sha256"]):
            return _receipt("held","scope_or_record_mismatch")
    alternatives = {
        key: {"revision":row["revision"],"content_sha256":row["content_sha256"]}
        for key,row in (("local",local),("incoming",incoming))
    }
    same = []
    for side in (local,incoming):
        if (side["parent_revision"],side["parent_content_sha256"]) != (
                base["revision"],base["content_sha256"]):
            return _receipt("held","common_baseline_not_confirmed")
    for side in (local,incoming):
        if side["revision"] == base["revision"]:
            if side["content_sha256"] != base["content_sha256"]:
                return _receipt("conflict_held","same_revision_content_conflict", alternatives=alternatives)
            same.append(True)
        elif side["revision"] == base["revision"]+1:
            same.append(False)
        else:
            return _receipt("held","nonadjacent_or_stale_revision")
    if same == [True,True]:
        return _receipt("unchanged_metadata","both_match_baseline", alternatives=alternatives)
    if same[0] != same[1]:
        return _receipt("review_required","one_side_descendant", alternatives=alternatives)
    if local["content_sha256"] == incoming["content_sha256"]:
        return _receipt("review_required","matching_descendant_metadata", alternatives=alternatives)
    return _receipt("conflict_held","divergent_descendants", alternatives=alternatives)

def _unique(pairs):
    result = {}
    for key,value in pairs:
        if key in result:
            raise ValueError("duplicate_key")
        result[key]=value
    return result

def main():
    """Read one bounded JSON fixture from stdin; emit a nonselecting receipt."""
    try:
        raw = sys.stdin.buffer.read(MAX_INPUT+1)
        if not raw or len(raw)>MAX_INPUT:
            raise ValueError("invalid_input_size")
        request = json.loads(raw, object_pairs_hook=_unique)
        report = preview(request)
    except (ValueError, UnicodeError, RecursionError, OSError):
        report = _receipt("held","invalid_review_input")
    print(json.dumps(report,sort_keys=True,separators=(",",":")))
    return 0 if report["status"] == "unchanged_metadata" else 2

if __name__ == "__main__":
    raise SystemExit(main())
