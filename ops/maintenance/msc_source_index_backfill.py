#!/usr/bin/env python3
"""PR37-096: offline, bounded source-index maintenance; preview by default.

Use only on a stopped Master instance or an offline backup. OS access to the
database is required. Never creates a database, grants authority, or rewrites
historical cycle receipts.
"""
import argparse
from contextlib import closing
import json
from pathlib import Path
import sqlite3
import sys

def maintain(path,*,after="",limit=32,apply=False):
    from services.fabric.msc_source_withdrawal import backfill
    if type(apply) is not bool:
        raise ValueError("source_index_apply_invalid")
    path=Path(path).resolve(strict=True)
    if not path.is_file():
        raise ValueError("source_index_database_invalid")
    with closing(sqlite3.connect(path.as_uri()+"?mode=rw",uri=True,timeout=10)) as con:
        con.execute("PRAGMA foreign_keys=ON")
        con.execute("BEGIN IMMEDIATE")
        try:
            result=backfill(con,after=after,limit=limit)
            if apply:
                con.commit()
            else:
                con.rollback()
        except BaseException:
            con.rollback()
            raise
    return {**result,"committed":apply,"preview":not apply}

def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db",required=True,type=Path,help="Existing offline cognitive-cycle SQLite database")
    parser.add_argument("--after",default="")
    parser.add_argument("--limit",type=int,default=32)
    parser.add_argument("--apply",action="store_true",help="Commit this page; default is rollback-only preview")
    args=parser.parse_args(argv)
    try:
        result=maintain(args.db,after=args.after,limit=args.limit,apply=args.apply)
    except (OSError,ValueError,sqlite3.Error,KeyError,TypeError):
        print(json.dumps({"ok":False,"error":"source_index_maintenance_failed","committed":False}))
        return 2
    print(json.dumps({"ok":True,**result},sort_keys=True))
    return 0

if __name__=="__main__":
    sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
    raise SystemExit(main())
