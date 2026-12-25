#!/usr/bin/env python3
"""Read-only consistency report for PR37's planning ledger and workstreams.

This reports documented statuses, not runtime verification or release acceptance.
It does not import MSC services, modify files, or contact a server.
"""
from __future__ import annotations

import argparse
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
ID_PATTERN = re.compile(r"PR37-([0-9]{3})\Z")


class LedgerError(ValueError):
    """The planning documents are incomplete or disagree."""


@dataclass(frozen=True)
class Row:
    number: int
    title: str
    status: str


def _parse_table(text: str, header: str, *, source: str, detail: bool) -> list[Row]:
    lines = text.splitlines()
    starts = [i for i, line in enumerate(lines) if line.strip() == header]
    if len(starts) != 1:
        raise LedgerError(f"{source}: expected exactly one transaction table")
    start = starts[0]
    expected_columns = 4 if detail else 3
    if start + 1 >= len(lines):
        raise LedgerError(f"{source}: missing table separator")
    separator = lines[start + 1].strip()
    if not re.fullmatch(r"\|(?:\s*:?-{3,}:?\s*\|){" + str(expected_columns) + r"}", separator):
        raise LedgerError(f"{source}: invalid table separator")
    rows = []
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
        if detail:
            title, criterion, status = cells[1:]
            if not criterion:
                raise LedgerError(f"{source}:{offset}: missing acceptance criterion")
        else:
            status, title = cells[1:]
        if not title or status not in STATUSES:
            raise LedgerError(f"{source}:{offset}: missing title or unknown status")
        rows.append(Row(int(match.group(1)), title, status))
    return rows


def _require_sequence(rows: list[Row], first: int, last: int, source: str) -> None:
    if [row.number for row in rows] != list(range(first, last + 1)):
        raise LedgerError(f"{source}: expected consecutive unique IDs {first:03d}–{last:03d}")


def _counts(rows: list[Row]) -> dict[str, int]:
    counts = Counter(row.status for row in rows)
    return {status: counts[status] for status in STATUSES}


def report(plans_dir: Path) -> dict:
    """Compare the canonical table to all ten detailed tables, without writing."""
    master = _parse_table((plans_dir / "README.md").read_text(encoding="utf-8"),
                          MASTER_HEADER, source="README.md", detail=False)
    _require_sequence(master, 1, TRANSACTION_COUNT, "README.md")
    if len({row.title for row in master}) != TRANSACTION_COUNT:
        raise LedgerError("README.md: transaction titles must be distinct")
    workstreams = []
    expected_files = set(plans_dir.glob("workstream-*.md"))
    used_files = set()
    for number in range(1, WORKSTREAM_COUNT + 1):
        matches = sorted(plans_dir.glob(f"workstream-{number:02d}-*.md"))
        if len(matches) != 1:
            raise LedgerError(f"workstream {number:02d}: expected exactly one planning document")
        source = matches[0]
        used_files.add(source)
        rows = _parse_table(source.read_text(encoding="utf-8"), DETAIL_HEADER,
                            source=source.name, detail=True)
        first = (number - 1) * WORKSTREAM_SIZE + 1
        last = number * WORKSTREAM_SIZE
        _require_sequence(rows, first, last, source.name)
        for canonical, detail in zip(master[first - 1:last], rows):
            if canonical != detail:
                raise LedgerError(f"{source.name}: PR37-{canonical.number:03d} differs from canonical title/status")
        workstreams.append({"workstream": number, "first": first, "last": last,
                            "counts": _counts(rows)})
    if expected_files != used_files:
        raise LedgerError("unexpected additional workstream planning documents")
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


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--plans-dir", type=Path,
                        default=Path(__file__).resolve().parents[1] / "docs/planning/pr37")
    parser.add_argument("--format", choices=("text", "json"), default="text")
    args = parser.parse_args(argv)
    try:
        result = report(args.plans_dir)
    except (OSError, UnicodeError, LedgerError) as exc:
        print(f"LEDGER INVALID: {exc}", file=sys.stderr)
        return 1
    if args.format == "json":
        print(json.dumps(result, indent=2))
    else:
        print(f"PR37 documented ledger: {result['transaction_count']} transactions, {result['workstream_count']} matched workstreams")
        for status, count in result["counts"].items():
            print(f"{status}: {count}")
        first = result["first_open"]
        print(f"First OPEN: PR37-{first:03d}" if first else "First OPEN: none")
        print("Documentation consistency only; no runtime validation or release approval.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
