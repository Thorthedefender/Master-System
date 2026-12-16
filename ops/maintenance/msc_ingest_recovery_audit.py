"""Read-only current recovery census; historical reference not a live baseline."""
import argparse
import json
import sqlite3
import sys
from pathlib import Path
from datetime import datetime, timezone

if __package__ in (None,""):
    sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from services.ingest.msc_ingest_recovery_control import legacy_block_summary


def audit(path):
    with sqlite3.connect(Path(path).resolve().as_uri()+"?mode=ro",uri=True) as conn:
        conn.execute("PRAGMA query_only=ON")
        conn.execute("BEGIN")
        result=legacy_block_summary(conn)
        return {"schema":"MSC-PR36-BLOCKED-RECOVERY-AUDIT-1.0",
                "captured_at":datetime.now(timezone.utc).isoformat(),
                "historical_reference":{"count":17,"definition_verified":False},
                "current_workflow_census":result,"comparable_to_reference":False,
                "database_write_performed":False,"recovery_performed":False}


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("db",type=Path)
    print(json.dumps(audit(parser.parse_args().db),indent=2,sort_keys=True))
