#!/usr/bin/env python3
"""Read-only consistency report for PR37's planning ledger and workstreams.

This reports documented statuses, not runtime verification or release acceptance.
It does not import MSC services, modify files, or contact a server.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

TRANSACTION_COUNT = 500
WORKSTREAM_COUNT = 10
WORKSTREAM_SIZE = 50
STATUSES = (
    "OPEN", "IN_PROGRESS", "IMPLEMENTED_VALIDATION_PENDING",
    "PARTIAL_VALIDATION_PENDING", "VERIFIED", "PARTIAL", "BLOCKED",
    "DEFERRED_OWNER_APPROVED",
)
MASTER_HEADER = "| Transaction | Status | Major fix / upgrade |"
DETAIL_HEADER = "| Transaction | Major fix / upgrade | Proposed minimum acceptance criterion | Status |"
HEAVY_HEADER = "| Transaction | Repair investigation and correction | Major upgrade deliverable | Required adverse scenario / evidence |"
SCOPE_FIELDS = ("acceptance_criterion", "repair_investigation", "upgrade_deliverable", "adverse_scenario")
ID_PATTERN = re.compile(r"PR37-([0-9]{3})\Z")


class LedgerError(ValueError):
    """The planning documents are incomplete or disagree."""


@dataclass(frozen=True)
class Row:
    number: int
    title: str
    status: str


def _table_cells(text: str, header: str, *, source: str, expected_columns: int):
    lines = text.splitlines()
    starts = [i for i, line in enumerate(lines) if line.strip() == header]
    if len(starts) != 1:
        raise LedgerError(f"{source}: expected exactly one transaction table")
    start = starts[0]
    if start + 1 >= len(lines):
        raise LedgerError(f"{source}: missing table separator")
    separator = lines[start + 1].strip()
    if not re.fullmatch(r"\|(?:\s*:?-{3,}:?\s*\|){" + str(expected_columns) + r"}", separator):
        raise LedgerError(f"{source}: invalid table separator")
    for offset, line in enumerate(lines[start + 2:], start + 3):
        line = line.strip()
        if not line.startswith("|"):
            break
        if not line.endswith("|"):
            raise LedgerError(f"{source}:{offset}: incomplete row")
        cells = [cell.strip() for cell in re.split(r"(?<!\\)\|", line[1:-1])]
        if len(cells) != expected_columns:
            raise LedgerError(f"{source}:{offset}: expected {expected_columns} table cells")
        match = ID_PATTERN.fullmatch(cells[0])
        if not match:
            raise LedgerError(f"{source}:{offset}: invalid transaction ID")
        yield int(match.group(1)), offset, cells[1:]


def _parse_table(text: str, header: str, *, source: str, detail: bool,
                 criteria: dict[int, str] | None = None) -> list[Row]:
    rows = []
    for number, offset, cells in _table_cells(text, header, source=source, expected_columns=4 if detail else 3):
        if detail:
            title, criterion, status = cells
            if not criterion:
                raise LedgerError(f"{source}:{offset}: missing acceptance criterion")
            if criteria is not None:
                criteria[number] = criterion
        else:
            status, title = cells
        if not title or status not in STATUSES:
            raise LedgerError(f"{source}:{offset}: missing title or unknown status")
        rows.append(Row(number, title, status))
    return rows


def _require_sequence(rows: list[Row], first: int, last: int, source: str) -> None:
    if [row.number for row in rows] != list(range(first, last + 1)):
        raise LedgerError(f"{source}: expected consecutive unique IDs {first:03d}–{last:03d}")


def _counts(rows: list[Row]) -> dict[str, int]:
    counts = Counter(row.status for row in rows)
    return {status: counts[status] for status in STATUSES}


def _read_validated(plans_dir: Path, *, audit_scope: bool = False) -> tuple[list[Row], list[dict], dict[int, tuple[str, ...]], dict]:
    """Validate tables and fingerprint the exact bytes parsed, without writing."""
    files = {}

    def read_source(path: Path) -> str:
        raw = path.read_bytes()
        files[path.name] = hashlib.sha256(raw).hexdigest()
        return raw.decode("utf-8")

    master = _parse_table(read_source(plans_dir / "README.md"),
                          MASTER_HEADER, source="README.md", detail=False)
    _require_sequence(master, 1, TRANSACTION_COUNT, "README.md")
    if len({row.title for row in master}) != TRANSACTION_COUNT:
        raise LedgerError("README.md: transaction titles must be distinct")
    workstreams = []
    scope = {}
    expected_files = set(plans_dir.glob("workstream-*.md"))
    used_files = set()
    for number in range(1, WORKSTREAM_COUNT + 1):
        matches = sorted(plans_dir.glob(f"workstream-{number:02d}-*.md"))
        if len(matches) != 1:
            raise LedgerError(f"workstream {number:02d}: expected exactly one planning document")
        source = matches[0]
        used_files.add(source)
        text = read_source(source)
        criteria = {} if audit_scope else None
        rows = _parse_table(text, DETAIL_HEADER, source=source.name, detail=True,
                            criteria=criteria)
        first = (number - 1) * WORKSTREAM_SIZE + 1
        last = number * WORKSTREAM_SIZE
        _require_sequence(rows, first, last, source.name)
        if audit_scope:
            heavy = list(_table_cells(text, HEAVY_HEADER, source=source.name, expected_columns=4))
            if [item[0] for item in heavy] != list(range(first, last + 1)):
                raise LedgerError(f"{source.name}: heavy packages must match consecutive transaction IDs")
            for item, offset, fields in heavy:
                if not all(fields):
                    raise LedgerError(f"{source.name}:{offset}: incomplete heavy package")
                scope[item] = (criteria[item], *fields)
        for canonical, detail in zip(master[first - 1:last], rows):
            if canonical != detail:
                raise LedgerError(f"{source.name}: PR37-{canonical.number:03d} differs from canonical title/status")
        workstreams.append({"workstream": number, "first": first, "last": last,
                            "counts": _counts(rows)})
    if expected_files != used_files:
        raise LedgerError("unexpected additional workstream planning documents")
    # File names and raw-byte digests are canonicalized, independent of checkout
    # directory and filesystem timestamps. No repository identity is inferred.
    manifest = json.dumps(files, sort_keys=True, separators=(",", ":"),
                          ensure_ascii=True).encode("ascii")
    snapshot = {"algorithm": "sha256", "manifest_sha256": hashlib.sha256(manifest).hexdigest(),
                "files": dict(sorted(files.items()))}
    return master, workstreams, scope, snapshot


def _summarize(master: list[Row], workstreams: list[dict]) -> dict:
    counts = _counts(master)
    return {
        "scope": "documented transaction status only",
        "transaction_count": len(master),
        "workstream_count": len(workstreams),
        "counts": counts,
        "first_open": next((row.number for row in master if row.status == "OPEN"), None),
        "partial_pending": [row.number for row in master if row.status == "PARTIAL_VALIDATION_PENDING"],
        "workstreams": workstreams,
    }


def report(plans_dir: Path, baseline_plans_dir: Path | None = None, *, audit_scope: bool = False) -> dict:
    """Validate a snapshot and optionally compare it with another full snapshot."""
    master, workstreams, scope, snapshot = _read_validated(plans_dir, audit_scope=audit_scope)
    result = _summarize(master, workstreams)
    result["snapshot"] = snapshot
    if audit_scope:
        result["scope_audit"] = {
            "scope": "documented acceptance criteria and heavy packages only",
            "transaction_count": len(scope),
            "fields_per_transaction": len(SCOPE_FIELDS),
            "nonempty_field_count": len(scope) * len(SCOPE_FIELDS),
        }
    if baseline_plans_dir is not None:
        baseline, _, baseline_scope, baseline_snapshot = _read_validated(baseline_plans_dir, audit_scope=audit_scope)
        result["snapshot_comparison"] = {
            "baseline_manifest_sha256": baseline_snapshot["manifest_sha256"],
            "changed_files": sorted(name for name in snapshot["files"].keys() | baseline_snapshot["files"].keys()
                                    if snapshot["files"].get(name) != baseline_snapshot["files"].get(name)),
        }
        changes = []
        for before, after in zip(baseline, master):
            if before != after:
                changes.append({
                    "transaction": after.number,
                    "previous_status": before.status,
                    "current_status": after.status,
                    "title_changed": before.title != after.title,
                })
        if audit_scope:
            scope_changes = []
            for number in scope:
                fields = [name for name, before, after in zip(SCOPE_FIELDS, baseline_scope[number], scope[number])
                          if before != after]
                if fields:
                    scope_changes.append({"transaction": number, "changed_fields": fields})
            result["scope_audit"]["comparison"] = {"changed_count": len(scope_changes), "changes": scope_changes}
        before_counts = _counts(baseline)
        result["comparison"] = {
            "scope": "documented title/status changes between two validated snapshots only",
            "changed_count": len(changes),
            "changes": changes,
            "status_count_delta": {
                status: result["counts"][status] - before_counts[status]
                for status in STATUSES
            },
        }
    return result


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--plans-dir", type=Path,
                        default=Path(__file__).resolve().parents[1] / "docs/planning/pr37")
    parser.add_argument("--baseline-plans-dir", type=Path,
                        help="compare with an independently selected older planning snapshot")
    parser.add_argument("--audit-scope", action="store_true",
                        help="also validate all acceptance criteria and heavy packages; compare their fields if a baseline is supplied")
    parser.add_argument("--format", choices=("text", "json"), default="text")
    args = parser.parse_args(argv)
    try:
        result = report(args.plans_dir, args.baseline_plans_dir, audit_scope=args.audit_scope)
    except (OSError, UnicodeError, LedgerError) as exc:
        print(f"LEDGER INVALID: {exc}", file=sys.stderr)
        return 1
    if args.format == "json":
        print(json.dumps(result, indent=2))
    else:
        print(f"PR37 documented ledger: {result['transaction_count']} transactions, {result['workstream_count']} matched workstreams")
        for status, count in result["counts"].items():
            print(f"{status}: {count}")
        print(f"Planning snapshot SHA-256: {result['snapshot']['manifest_sha256']}")
        if "snapshot_comparison" in result:
            raw = result["snapshot_comparison"]
            print(f"Baseline planning snapshot SHA-256: {raw['baseline_manifest_sha256']}")
            print(f"Source documents with changed bytes: {len(raw['changed_files'])}")
            for name in raw["changed_files"]:
                print(f"  {name}")
        first = result["first_open"]
        print(f"First OPEN: PR37-{first:03d}" if first else "First OPEN: none")
        if "comparison" in result:
            comparison = result["comparison"]
            print(f"Transactions with changed titles/statuses: {comparison['changed_count']}")
            for change in comparison["changes"]:
                title_note = " (title changed)" if change["title_changed"] else ""
                print(f"PR37-{change['transaction']:03d}: {change['previous_status']} -> "
                      f"{change['current_status']}{title_note}")
        if "scope_audit" in result:
            audit = result["scope_audit"]
            print(f"Scope audit: {audit['transaction_count']} transactions, {audit['nonempty_field_count']} nonempty scope fields")
            if "comparison" in audit:
                print(f"Transactions with changed scope fields: {audit['comparison']['changed_count']}")
                for change in audit["comparison"]["changes"]:
                    print(f"PR37-{change['transaction']:03d}: {', '.join(change['changed_fields'])}")
        print("Documentation consistency only; no runtime validation or release approval.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
