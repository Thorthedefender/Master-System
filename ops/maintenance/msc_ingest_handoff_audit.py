"""Read-only handoff invariant audit for an owner-authorized database copy."""
import argparse
import json
import sqlite3
import sys
from pathlib import Path
from datetime import datetime,timezone

if __package__ in (None,""):
    sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from services.ingest.msc_ingest_handoff_contract import invariant_audit


def audit(path):
    with sqlite3.connect(Path(path).resolve().as_uri()+"?mode=ro",uri=True) as c:
        c.row_factory=sqlite3.Row
        c.execute("PRAGMA query_only=ON")
        c.execute("BEGIN")
        return {"captured_at":datetime.now(timezone.utc).isoformat(),
                "invariants":invariant_audit(c),"replay_performed":False}


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("db",type=Path)
    print(json.dumps(audit(parser.parse_args().db),indent=2,sort_keys=True))
