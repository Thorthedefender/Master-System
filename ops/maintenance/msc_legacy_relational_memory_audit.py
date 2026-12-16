"""Read-only aggregate legacy relational memory inventory.

The original database, IDs, source references and contents are never rewritten or
copied into the scoped technical store. All legacy records are unverified for
that store until an independently authorized migration exists.
"""
import argparse
import json
import sqlite3
from pathlib import Path

SCHEMA="MSC-PR36-LEGACY-RELATIONAL-REVIEW-1.0"


def audit(path):
    path=Path(path).resolve()
    if not path.is_file():
        return {"schema":SCHEMA,"ok":False,"error":"database_missing","legacy_count":None}
    try:
        with sqlite3.connect(path.as_uri()+"?mode=ro",uri=True,timeout=5) as c:
            c.execute("PRAGMA query_only=ON")
            c.execute("BEGIN")
            columns={r[1] for r in c.execute("PRAGMA table_info(memories)")}
            if not {"memory_id","kind","source_kind","source_ref"}<=columns:
                return {"schema":SCHEMA,"ok":False,"error":"unsupported_legacy_schema","legacy_count":None}
            total,missing=c.execute("""SELECT COUNT(*),COALESCE(SUM(CASE WHEN
                source_kind IS NULL OR trim(source_kind)='' OR source_ref IS NULL OR trim(source_ref)=''
                THEN 1 ELSE 0 END),0) FROM memories WHERE kind='relational'""").fetchone()
            return {"schema":SCHEMA,"ok":True,"legacy_count":total,
                "holds":{"missing_source_reference":missing,"unverified_source_permission":total-missing},
                "promoted":0,"original_records_modified":False,"read_only":True,
                "scope":"owner_authorized_database_copy","content_exported":False}
    except sqlite3.Error:
        return {"schema":SCHEMA,"ok":False,"error":"legacy_inventory_unavailable","legacy_count":None}


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("database",help="Explicit owner-authorized legacy Memory Fabric database copy")
    args=parser.parse_args()
    print(json.dumps(audit(args.database),indent=2,sort_keys=True))
