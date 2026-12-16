"""PR36 read-only aggregate ingest backlog audit (no artifact content or identifiers)."""
from __future__ import annotations

import argparse
from contextlib import closing
import json
from pathlib import Path
import sqlite3
import sys

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from services.ingest.msc_ingest_queue_metrics import (
    active_backlog, active_reason_counts, classify_reason,
)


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
        totals, combined = active_backlog(conn)
        return {
            "schema": "MSC-PR36-REVIEW-AUDIT-1.1",
            "historical_disposition_counts": historical,
            "current_staged_totals": totals,
            "current_staged_combined": combined,
            "reason_taxonomy": "MSC-INGEST-REVIEW-REASON-1.0",
            "reason_counts": active_reason_counts(conn),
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
