"""Read-only PR33 repository coverage audit; not source/native acceptance."""
from __future__ import annotations

import re
from collections import Counter

_BUILD = re.compile(r"^- \[([ x])\] \*\*(\d{1,3})\s+—[^\n]*", re.M)
_COVERAGE = re.compile(r"^- \[([ x])\] \*\*Transaction (\d{1,3}) / [^\n]*", re.M)
_CAP = re.compile(r"(?:LT-AUDIT-MIG-|LT-FS0[23]-CAP-)(\d{3})\b")
_GAP = re.compile(r"\bGAP-(\d{3})\b")


def _missing(values, first, last):
    return sorted(set(range(first, last + 1)) - set(values))


def _duplicates(values):
    return sorted(key for key, count in Counter(values).items() if count > 1)


def audit_coverage(build: str, coverage: str, inventory: dict, pat: list) -> dict:
    """Count and cross-check committed identities, never certify live source bytes."""
    transactions = []
    capabilities = []
    gaps = []
    open_transactions = []
    for match in _BUILD.finditer(build):
        number = int(match[2])
        transactions.append(number)
        checked = match[1] == "x"
        if not checked:
            open_transactions.append(number)
        cap = _CAP.search(match[0])
        gap = _GAP.search(match[0])
        if cap:
            capabilities.append({"capability": int(cap[1]), "transaction": number,
                                 "ledger_checked": checked})
        if gap and 275 <= number <= 296:
            gaps.append(int(gap[1]))
    receipts = Counter(int(m[2]) for m in _COVERAGE.finditer(coverage) if m[1] == "x")
    for row in capabilities:
        row["inline_coverage_receipt_count"] = receipts[row["transaction"]]
    source = inventory.get("records", [])
    paths = [row.get("path") for row in source]
    ids = [row.get("file_id") for row in source]
    pat_ids = [row["id"] for row in pat]
    expected_pat = {f"PAT-{n:03d}" for n in range(1, 121)}
    invalid_pat = [row["id"] for row in pat if row["id"] not in expected_pat
                   or row.get("domain") != "ABCDEFGHIJKL"[(int(row["id"][4:])-1)//10]
                   or row.get("criticality") not in {"BLOCKING", "REQUIRED"}]
    # Preserve the original PAT risk classification, not merely its vocabulary.
    # Domains G, H and J are REQUIRED; all other domains are BLOCKING.
    invalid_criticality = [row["id"] for row in pat
                           if row["id"] in expected_pat and row.get("criticality") != (
                               "REQUIRED" if (61 <= int(row["id"][4:]) <= 80
                                              or 91 <= int(row["id"][4:]) <= 100)
                               else "BLOCKING")]
    defects = {
        "missing_transactions": _missing(transactions, 0, 543),
        "duplicate_transactions": _duplicates(transactions),
        "unexpected_transaction_numbers": sorted(set(transactions) - set(range(544))),
        "missing_capabilities": _missing([r["capability"] for r in capabilities], 1, 483),
        "duplicate_capabilities": _duplicates([r["capability"] for r in capabilities]),
        "unexpected_capabilities": sorted({r["capability"] for r in capabilities} - set(range(1,484))),
        "unchecked_capabilities": sorted(r["capability"] for r in capabilities if not r["ledger_checked"]),
        "missing_gaps": _missing(gaps, 1, 22),
        "duplicate_gaps": _duplicates(gaps),
        "unexpected_gaps": sorted(set(gaps) - set(range(1, 23))),
        "invalid_pat_criticality_assignments": invalid_criticality,
        "source_count_mismatch": len(source) != 569,
        "invalid_or_duplicate_source_identity": any(not isinstance(x, str) or not x for x in paths + ids)
              or len(set(paths)) != len(paths) or len(set(ids)) != len(ids),
        "missing_pat_ids": sorted(expected_pat - set(pat_ids)),
        "duplicate_pat_ids": _duplicates(pat_ids),
        "invalid_pat_ids_or_domains": invalid_pat,
    }
    return {
        "schema": "MSC-PR33-REPOSITORY-COVERAGE-AUDIT-1.0",
        "transaction_count": len(transactions),
        "capability_count": len(capabilities),
        "gap_count": len(gaps),
        "source_inventory_records": len(source),
        "source_records_without_locked_version": sum(not row.get("version_id") for row in source),
        "pat_count": len(pat),
        "pat_criticality_counts": dict(Counter(row.get("criticality") for row in pat)),
        "open_transactions": sorted(open_transactions),
        "duplicate_inline_receipt_transactions": sorted(n for n, count in receipts.items() if count > 1),
        "structural_defects": defects,
        "repository_structure_pass": not any(defects.values()),
        "capabilities": sorted(capabilities, key=lambda row: row["capability"]),
        "live_source_bytes_verified": False,
        "source_parity_verified": False,
        "native_acceptance_verified": False,
        "release_authorized": False,
    }
