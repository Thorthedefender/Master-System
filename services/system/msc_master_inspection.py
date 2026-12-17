"""PR37-035: redacted, read-only operational inspection of the Master DB.

Only fixed SQL projections and bounded pagination are allowed. No row IDs,
free-text, paths, credentials, settings values or raw evidence are emitted.
The owner-facing legacy routes retain their existing detailed response contract.
"""
from contextlib import closing
from pathlib import Path
import sqlite3
from urllib.parse import parse_qs

from services.system.msc_master_ownership import owned_path

INSPECTION_PATH = "/api/master/inspection"
MAX_LIMIT = 100
MAX_OFFSET = 10000
MAX_QUERY = 256

# Rowid is internal ordering only, never returned. Status values are mapped
# to fixed vocabularies; unknown stored values cannot become response text.
_LANES = {
    "issues": ("issues", "severity,status", "updated_at DESC,id",
               (("critical","error","high","warning","info","low"), ("open","resolved","closed"))),
    "tasks": ("tasks", "status,priority", "created_at DESC,id",
              (("todo","pending","running","done","cancelled","blocked"), ("critical","high","normal","low","warning","error"))),
    "proposals": ("proposals", "status,risk", "created_at DESC,id",
                  (("draft","approved","rejected","deferred","completed"), ("critical","high","medium","low","unknown"))),
    "health": ("health_runs", "status", "created_at DESC,id",
               (("healthy","degraded","failed"),)),
    "capabilities": ("capabilities", "implementation_status,health_status", "route",
                     (("implemented","healthy","placeholder","shell","implemented_with_placeholder_contract"), ("unknown","pass","warn","fail","healthy"))),
}


def parse_inspection_query(query):
    if type(query) is not str or len(query) > MAX_QUERY:
        raise ValueError("invalid_inspection_query")
    values = parse_qs(query, keep_blank_values=True, strict_parsing=True, max_num_fields=3)
    if set(values) - {"lane","limit","offset"} or any(len(v) != 1 for v in values.values()):
        raise ValueError("invalid_inspection_query")
    lane = values.get("lane", ["issues"])[0]
    if lane not in _LANES:
        raise ValueError("invalid_inspection_lane")
    def number(key, default, minimum, maximum):
        raw = values.get(key, [str(default)])[0]
        if not raw.isascii() or not raw.isdecimal() or len(raw) > 6:
            raise ValueError("invalid_inspection_page")
        value = int(raw)
        if not minimum <= value <= maximum:
            raise ValueError("invalid_inspection_page")
        return value
    return lane, number("limit", 50, 1, MAX_LIMIT), number("offset", 0, 0, MAX_OFFSET)


def inspect_status(path, query=""):
    lane, limit, offset = parse_inspection_query(query)
    path = Path(path)
    if path.name != "master.db":
        raise ValueError("invalid_inspection_store")
    path = owned_path(path.parent, "server", path.name)
    table, fields, order, vocabularies = _LANES[lane]
    with closing(sqlite3.connect(path.as_uri()+"?mode=ro", uri=True, timeout=.5)) as con:
        con.execute("PRAGMA query_only=ON")
        con.execute("BEGIN")
        total = con.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
        rows = con.execute(f"SELECT {fields} FROM {table} ORDER BY {order} LIMIT ? OFFSET ?",
                           (limit, offset)).fetchall()
    names = fields.split(",")
    items = [{key: value if isinstance(value,str) and value in allowed else "unknown"
              for key,value,allowed in zip(names,row,vocabularies)} for row in rows]
    more = offset + len(items) < total
    return {"ok":True,"schema":"MSC-MASTER-INSPECTION-1.0","lane":lane,
            "items":items,"count":len(items),"total_count":total,
            "limit":limit,"offset":offset,"has_more":more,
            "next_offset":offset+len(items) if more and offset+len(items)<=MAX_OFFSET else None,
            "pagination_ceiling_reached":more and offset+len(items)>MAX_OFFSET,
            "redacted":True,"read_only":True,"snapshot_scope":"single_request",
            "cross_page_snapshot":False,"refresh_performed":False,"grants_authority":False}
