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
MAX_SNAPSHOT_PAGES = 10
INSPECTION_API_VERSION = "1"


class UnsupportedInspectionVersion(ValueError):
    pass


class InvalidVersionedInspectionPage(ValueError):
    pass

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


def _parse_inspection_request(query):
    if type(query) is not str or len(query) > MAX_QUERY:
        raise ValueError("invalid_inspection_query")
    values = parse_qs(query, keep_blank_values=True, strict_parsing=True, max_num_fields=5)
    if set(values) - {"lane","limit","offset","snapshot_pages","api_version"} or any(len(v) != 1 for v in values.values()):
        raise ValueError("invalid_inspection_query")
    explicit_version = "api_version" in values
    if explicit_version and values["api_version"][0] != INSPECTION_API_VERSION:
        raise UnsupportedInspectionVersion("unsupported_inspection_version")
    def invalid_page(reason):
        if explicit_version:
            raise InvalidVersionedInspectionPage("invalid_inspection_page")
        raise ValueError(reason)
    lane = values.get("lane", ["issues"])[0]
    if lane not in _LANES:
        raise ValueError("invalid_inspection_lane")
    def number(key, default, minimum, maximum):
        raw = values.get(key, [str(default)])[0]
        if not raw.isascii() or not raw.isdecimal() or len(raw) > 6:
            invalid_page("invalid_inspection_page")
        value = int(raw)
        if not minimum <= value <= maximum:
            invalid_page("invalid_inspection_page")
        return value
    limit=number("limit",50,1,MAX_LIMIT)
    offset=number("offset",0,0,MAX_OFFSET)
    pages=number("snapshot_pages",1,1,MAX_SNAPSHOT_PAGES) if "snapshot_pages" in values else None
    # The existing maximum 100 returned rows remains unchanged. Snapshot
    # cursor traversal starts from the first key and is confined to one read.
    if pages is not None and ("offset" in values or limit*pages>MAX_LIMIT):
        invalid_page("invalid_inspection_snapshot_budget")
    return lane,limit,offset,pages


def parse_inspection_query(query):
    lane,limit,offset,pages=_parse_inspection_request(query)
    if pages is not None:
        raise ValueError("snapshot_query_requires_snapshot_entrypoint")
    return lane,limit,offset


def _keyset_page(con, table, fields, order, cursor, limit):
    if order=="route":
        keys="route"
        where="WHERE route>?" if cursor is not None else ""
        args=tuple(cursor) if cursor is not None else ()
        key_count=1
    else:
        # All ordering options derive exclusively from the fixed lane catalog.
        stamp=order.split()[0]
        if stamp not in {"created_at","updated_at"}:
            raise ValueError("invalid_inspection_order")
        keys=stamp+",id"
        where=f"WHERE ({stamp}<? OR ({stamp}=? AND id>?))" if cursor is not None else ""
        args=(cursor[0],cursor[0],cursor[1]) if cursor is not None else ()
        key_count=2
    rows=con.execute(f"SELECT {fields},{keys} FROM {table} {where} ORDER BY {order} LIMIT ?",
                     (*args,limit)).fetchall()
    if not rows:
        return [],None
    if any(type(value) is not str or not value for row in rows for value in row[-key_count:]):
        raise ValueError("invalid_inspection_ordering_key")
    next_cursor=tuple(rows[-1][-key_count:])
    if cursor is not None and next_cursor==cursor:
        raise ValueError("inspection_cursor_did_not_advance")
    return [tuple(row[:-key_count]) for row in rows],next_cursor


def _redact_rows(rows, fields, vocabularies):
    names=fields.split(",")
    return [{key:value if isinstance(value,str) and value in allowed else "unknown"
             for key,value,allowed in zip(names,row,vocabularies)} for row in rows]


def _snapshot_inspection(con,lane,limit,pages,total):
    table,fields,order,vocabularies=_LANES[lane]
    cursor=None
    selected=[]
    items=[]
    for i in range(pages):
        rows,cursor=_keyset_page(con,table,fields,order,cursor,limit)
        if not rows:
            break
        page=_redact_rows(rows,fields,vocabularies)
        items.extend(page)
        selected.append({"page":i+1,"count":len(page),"items":page})
        if len(rows)<limit or len(items)>=total:
            break
    # No serialized cursor or cross-request revision is exposed. If more
    # records exist, report incomplete scope rather than promise continuity.
    more=len(items)<total
    return {"ok":True,"schema":"MSC-MASTER-INSPECTION-1.0","lane":lane,
            "items":items,"count":len(items),"total_count":total,
            "limit":limit,"offset":0,"has_more":more,"next_offset":None,
            "pagination_ceiling_reached":more,"snapshot_pages":selected,
            "snapshot_scope":"single_request","cross_page_snapshot":True,
            "cross_request_continuation":False,"complete_scope_checked":not more,
            "redacted":True,"read_only":True,"refresh_performed":False,"grants_authority":False}


def inspect_status(path, query=""):
    lane, limit, offset, pages = _parse_inspection_request(query)
    path = Path(path)
    if path.name != "master.db":
        raise ValueError("invalid_inspection_store")
    path = owned_path(path.parent, "server", path.name)
    table, fields, order, vocabularies = _LANES[lane]
    with closing(sqlite3.connect(path.as_uri()+"?mode=ro", uri=True, timeout=.5)) as con:
        con.execute("PRAGMA query_only=ON")
        con.execute("BEGIN")
        total = con.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
        if pages is not None:
            return _snapshot_inspection(con,lane,limit,pages,total)
        rows = con.execute(f"SELECT {fields} FROM {table} ORDER BY {order} LIMIT ? OFFSET ?",
                           (limit, offset)).fetchall()
    items = _redact_rows(rows,fields,vocabularies)
    more = offset + len(items) < total
    return {"ok":True,"schema":"MSC-MASTER-INSPECTION-1.0","lane":lane,
            "items":items,"count":len(items),"total_count":total,
            "limit":limit,"offset":offset,"has_more":more,
            "next_offset":offset+len(items) if more and offset+len(items)<=MAX_OFFSET else None,
            "pagination_ceiling_reached":more and offset+len(items)>MAX_OFFSET,
            "redacted":True,"read_only":True,"snapshot_scope":"single_request",
            "cross_page_snapshot":False,"refresh_performed":False,"grants_authority":False}
