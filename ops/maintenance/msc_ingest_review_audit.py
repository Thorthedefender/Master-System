"""PR36 read-only aggregate ingest backlog audit (no artifact content or identifiers)."""
from __future__ import annotations

import argparse
from collections import Counter
from contextlib import closing
import json
from pathlib import Path
import sqlite3

REASON_MARKERS = (
    ("calibration candidates are never auto-promoted", "protected_calibration"),
    ("native domain intake is candidate-only and owner-reviewed", "protected_native_domain"),
    ("multimodal semantic extraction and identity attribution remain review-gated", "protected_multimodal"),
    ("person attribution unresolved", "unresolved_attribution"),
    ("manifest requested review", "explicit_review_request"),
    ("no confident route marker", "unclassified"),
)


def classify_reason(reason: str) -> str:
    text = (reason or "").lower()
    for marker, label in REASON_MARKERS:
        if marker in text:
            return label
    return "other_or_legacy"


def audit(db: Path) -> dict:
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
        buckets = Counter()
        for disposition, reason, count in conn.execute(
            """SELECT disposition, reason, count(*) FROM artifacts
               WHERE status='STAGED' AND disposition IN ('REVIEW_REQUIRED','QUARANTINE')
               GROUP BY disposition, reason"""
        ):
            buckets[(disposition, classify_reason(reason))] += count
        totals = {}
        for disposition, count, jobs in conn.execute(
            """SELECT disposition, count(*), count(DISTINCT job_id) FROM artifacts
               WHERE status='STAGED' AND disposition IN ('REVIEW_REQUIRED','QUARANTINE')
               GROUP BY disposition"""
        ):
            totals[disposition] = {"artifacts": count, "distinct_jobs": jobs}
        for disposition in ("REVIEW_REQUIRED", "QUARANTINE"):
            totals.setdefault(disposition, {"artifacts": 0, "distinct_jobs": 0})
        return {
            "schema": "MSC-PR36-REVIEW-AUDIT-1.0",
            "historical_disposition_counts": historical,
            "current_staged_totals": totals,
            "reason_counts": [
                {"disposition": disposition, "category": category, "artifacts": count}
                for (disposition, category), count in sorted(buckets.items())
            ],
            "automatic_approval_performed": False,
            "database_write_performed": False,
        }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("db", type=Path)
    args = parser.parse_args()
    print(json.dumps(audit(args.db), indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
