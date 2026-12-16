"""PR36 read-only aggregate ingest backlog audit (no artifact content or identifiers)."""
from __future__ import annotations

import argparse
from contextlib import closing
from datetime import datetime, timezone
import json
from pathlib import Path
import sqlite3
import sys

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from services.ingest.msc_ingest_review_evidence import review_clearance_metrics
from services.ingest.msc_ingest_queue_metrics import (
    active_backlog, active_reason_counts, classify_reason,
)
from services.ingest.msc_ingest_backlog_detail import (
    age_distribution, domain_breakdown, hourly_flow,
)
from services.ingest.msc_ingest_backlog_profile import (
    source_format_breakdown, confidence_distribution, review_gate_breakdown, extraction_coverage_breakdown,
)


def baseline_comparison(totals, *, captured_at):
    """Compare available review metrics without assuming equivalent counting rules."""
    return {
        "historical": {
            "period": "September 2026",
            "exact_timestamp_available": False,
            "source": "PR36 overnight planning baseline",
            "reported_review_required": 1493,
            "counting_definition_verified": False,
        },
        "fresh": {
            "captured_at_utc": captured_at.astimezone(timezone.utc).isoformat(),
            "active_staged_review_required_artifacts": totals["REVIEW_REQUIRED"]["artifacts"],
            "active_staged_review_required_distinct_jobs": totals["REVIEW_REQUIRED"]["distinct_jobs"],
            "active_staged_quarantine_artifacts": totals["QUARANTINE"]["artifacts"],
        },
        "comparable": False,
        "delta": None,
        "reason": "historical counting definition and exact timestamp are unverified; quarantine is not equivalent to blocked workflow",
        "other_baseline_metrics": "not measured by this ingest review audit",
    }


def audit(db: Path, *, as_of=None, hours=24) -> dict:
    uri = db.resolve(strict=True).as_uri() + "?mode=ro"
    with closing(sqlite3.connect(uri, uri=True)) as conn:
        conn.execute("PRAGMA query_only=ON")
        conn.execute("BEGIN")
        columns = {row[1] for row in conn.execute("PRAGMA table_info(artifacts)")}
        if not {"status", "disposition", "reason", "job_id"} <= columns:
            raise ValueError("Expected ingest artifacts schema is missing")
        historical = dict(conn.execute(
            "SELECT disposition, count(*) FROM artifacts GROUP BY disposition"
        ))
        totals, combined = active_backlog(conn)
        captured_at = datetime.now(timezone.utc)
        snapshot_time = as_of or captured_at
        return {
            "schema": "MSC-PR36-REVIEW-AUDIT-1.6",
            "baseline_comparison": baseline_comparison(totals, captured_at=snapshot_time),
            "historical_disposition_counts": historical,
            "current_staged_totals": totals,
            "current_staged_combined": combined,
            "reason_taxonomy": "MSC-INGEST-REVIEW-REASON-1.6",
            "reason_counts": active_reason_counts(conn),
            "queue_age": age_distribution(conn, as_of=snapshot_time),
            "hourly_flow": hourly_flow(conn, as_of=snapshot_time, hours=hours),
            "domain_breakdown": domain_breakdown(conn),
            "source_format_breakdown": source_format_breakdown(conn),
            "confidence_distribution": confidence_distribution(conn),
            "review_gate_breakdown": review_gate_breakdown(conn),
            "extraction_coverage": extraction_coverage_breakdown(conn),
            "clearance_metrics": (review_clearance_metrics(conn) if conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='audit_events'").fetchone() else {"available":False,"reason":"audit_events_unavailable"}),
            "automatic_approval_performed": False,
            "database_write_performed": False,
        }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("db", type=Path)
    parser.add_argument("--hours", type=int, choices=range(1, 169), default=24, metavar="1..168")
    parser.add_argument("--as-of", help="Explicit ISO-8601 snapshot reference time (with timezone)")
    args = parser.parse_args()
    as_of = datetime.fromisoformat(args.as_of) if args.as_of else None
    if as_of is not None and as_of.tzinfo is None:
        parser.error("--as-of requires timezone")
    print(json.dumps(audit(args.db, hours=args.hours, as_of=as_of), indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
