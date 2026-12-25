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


def _read_validated(plans_dir: Path) -> tuple[list[Row], list[dict]]:
    """Read matching canonical and detailed tables, without writing."""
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
    return master, workstreams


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


def report(plans_dir: Path, baseline_plans_dir: Path | None = None) -> dict:
    """Validate a snapshot and optionally compare it with another full snapshot."""
    master, workstreams = _read_validated(plans_dir)
    result = _summarize(master, workstreams)
    if baseline_plans_dir is not None:
        baseline, _ = _read_validated(baseline_plans_dir)
        changes = []
        for before, after in zip(baseline, master):
            if before != after:
                changes.append({
                    "transaction": after.number,
                    "previous_status": before.status,
                    "current_status": after.status,
                    "title_changed": before.title != after.title,
                })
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
    parser.add_argument("--format", choices=("text", "json"), default="text")
    args = parser.parse_args(argv)
    try:
        result = report(args.plans_dir, args.baseline_plans_dir)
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
        if "comparison" in result:
            comparison = result["comparison"]
            print(f"Transactions with changed titles/statuses: {comparison['changed_count']}")
            for change in comparison["changes"]:
                title_note = " (title changed)" if change["title_changed"] else ""
                print(f"PR37-{change['transaction']:03d}: {change['previous_status']} -> "
                      f"{change['current_status']}{title_note}")
        print("Documentation consistency only; no runtime validation or release approval.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
