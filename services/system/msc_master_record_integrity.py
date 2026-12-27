"""PR37-037: bounded record validation and logical quarantine before use.

This is a read/use fence, not physical relocation, repair, deletion or proof of
historical authenticity. Original rows remain intact for owner investigation.
"""
from contextlib import closing
import hashlib
import json
from pathlib import Path
import sqlite3
from urllib.parse import parse_qs

from services.system.msc_master_ownership import owned_path

INTEGRITY_PATH = "/api/master/record-integrity"
MAX_JSON_BYTES = 65536
MAX_ROWS = 100
MAX_OFFSET = 10000
_LANES = {
    "capabilities": ("route", "evidence", "route"),
    "health_runs": ("id", "summary", "created_at DESC,id"),
    "health_checks": ("id", "evidence", "created_at DESC,id"),
}
_IMPL = {"implemented","healthy","placeholder","shell","implemented_with_placeholder_contract"}
_HEALTH = {"unknown","pass","warn","fail"}


def _unique(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate_json_key")
        result[key] = value
    return result


def _reject_constant(_):
    raise ValueError("nonfinite_json")


def strict_object(raw):
    if type(raw) is not str or len(raw) > MAX_JSON_BYTES or len(raw.encode("utf-8")) > MAX_JSON_BYTES:
        raise ValueError("invalid_json_size_or_type")
    value = json.loads(raw, object_pairs_hook=_unique, parse_constant=_reject_constant)
    if type(value) is not dict:
        raise ValueError("invalid_json_shape")
    # Also reject numeric overflow (e.g. 1e999) after JSON decoding.
    json.dumps(value, allow_nan=False)
    return value


def _text(value, maximum=1024):
    return type(value) is str and 0 < len(value) <= maximum and not any(ord(c)<32 for c in value)


def inspect_record(lane, row):
    if lane not in _LANES:
        raise ValueError("unknown_integrity_lane")
    key, json_field, _ = _LANES[lane]
    if not isinstance(row, dict):
        return {"integrity_status":"quarantined","lane":lane,"record_reference":None,
                "reason":"invalid_record_shape","usable":False,"repair_required":True}
    reason = None
    try:
        if not _text(row.get(key)):
            reason = "invalid_record_identity"
        elif lane == "capabilities" and (not row[key].startswith("/master") or
                row.get("implementation_status") not in _IMPL or
                row.get("health_status") not in _HEALTH or not _text(row.get("contract_status"))):
            reason = "invalid_capability_state"
        elif lane == "health_runs" and (row.get("status") not in {"healthy","degraded","failed"} or
                type(row.get("duration_ms")) is not int or row["duration_ms"] < 0):
            reason = "invalid_health_run_state"
        elif lane == "health_checks" and (row.get("status") not in {"pass","warn","fail"} or
                not _text(row.get("name")) or not _text(row.get("run_id")) or
                type(row.get("target")) is not str or type(row.get("message")) is not str):
            reason = "invalid_health_check_state"
        if reason is None:
            try:
                parsed = strict_object(row.get(json_field))
                if lane == "capabilities" and any(type(parsed.get(k)) is not bool for k in
                        ("route_file_exists","contract_exists","functional_ui_wiring")):
                    reason = "invalid_capability_evidence_shape"
                elif lane == "health_runs":
                    keys = ("checks","passed","warnings","failures")
                    if (any(type(parsed.get(k)) is not int or parsed[k]<0 for k in keys)
                            or parsed["checks"] != sum(parsed[k] for k in keys[1:])
                            or row["status"] != ("failed" if parsed["failures"] else "degraded" if parsed["warnings"] else "healthy")):
                        reason = "invalid_health_summary"
            except (ValueError, TypeError, UnicodeError, RecursionError, OverflowError):
                reason = "invalid_persisted_json"
    except (ValueError, TypeError, KeyError):
        reason = "invalid_record_shape"
    if reason:
        # Digest of identity only provides a bounded correlation handle, not
        # authentication. No malformed data, identity or exception text leaves.
        identity = row.get(key)
        reference = hashlib.sha256(identity.encode("utf-8",errors="replace")).hexdigest() if type(identity) is str else None
        return {"integrity_status":"quarantined","lane":lane,"record_reference":reference,
                "reason":reason,"usable":False,"repair_required":True}
    result = dict(row)
    # Preserve the original health API serialization; capability evidence was
    # already decoded by its original reader.
    if lane == "capabilities":
        result[json_field] = parsed
    result.update(integrity_status="validated",usable=True)
    return result


def repair_preview(path, query=""):
    if type(query) is not str or len(query)>256:
        raise ValueError("invalid_integrity_query")
    args = parse_qs(query,keep_blank_values=True,strict_parsing=True,max_num_fields=3)
    if set(args)-{"lane","limit","offset"} or any(len(v)!=1 for v in args.values()):
        raise ValueError("invalid_integrity_query")
    lane = args.get("lane",["capabilities"])[0]
    if lane not in _LANES:
        raise ValueError("unknown_integrity_lane")
    def number(key, default, low, high):
        raw = args.get(key,[str(default)])[0]
        if not raw.isascii() or not raw.isdecimal() or len(raw)>6 or not low<=int(raw)<=high:
            raise ValueError("invalid_integrity_page")
        return int(raw)
    limit, offset = number("limit",50,1,MAX_ROWS), number("offset",0,0,MAX_OFFSET)
    path = Path(path)
    if path.name != "master.db":
        raise ValueError("invalid_integrity_store")
    path = owned_path(path.parent,"server",path.name)
    with closing(sqlite3.connect(path.as_uri()+"?mode=ro",uri=True,timeout=.5)) as con:
        con.row_factory = sqlite3.Row
        con.execute("PRAGMA query_only=ON")
        con.execute("BEGIN")
        total = con.execute(f"SELECT count(*) FROM {lane}").fetchone()[0]
        rows = con.execute(f"SELECT * FROM {lane} ORDER BY {_LANES[lane][2]} LIMIT ? OFFSET ?",(limit,offset)).fetchall()
        held = [item for item in (inspect_record(lane,dict(row)) for row in rows)
                if item["integrity_status"] == "quarantined"]
    more = offset+len(rows)<total
    return {"schema":"MSC-MASTER-RECORD-INTEGRITY-1.0","lane":lane,
            "checked":len(rows),"validated":len(rows)-len(held),"quarantined":held,
            "total_count":total,"limit":limit,"offset":offset,"has_more":more,
            "next_offset":offset+len(rows) if more and offset+len(rows)<=MAX_OFFSET else None,
            "pagination_ceiling_reached":more and offset+len(rows)>MAX_OFFSET,
            "complete_scope_checked":offset==0 and not more,
            "repair_preview":{"recommended_action":"owner_review_original_evidence" if held else "none_for_page",
                              "automatic_repair":False,"reconstruction_performed":False},
            "physical_quarantine":False,"read_only":True,"grants_authority":False}


def startup_record_review(con, *, limit=16):
    """Bounded read-only per-lane sample on the existing startup read handle.

    Missing or uninspected lanes are unknown, not clean. Only fixed metadata
    and bounded counts are returned; no record identities or content leave.
    """
    if type(limit) is not int or not 1 <= limit <= 32:
        raise ValueError("invalid_startup_record_sample")
    if con.execute("PRAGMA query_only").fetchone()[0] != 1:
        raise ValueError("startup_record_review_requires_read_only")
    columns = {
        "capabilities": ("route", "implementation_status", "health_status", "contract_status", "evidence"),
        "health_runs": ("id", "status", "duration_ms", "summary"),
        "health_checks": ("id", "status", "name", "run_id", "target", "message", "evidence"),
    }
    rows = []
    for lane, fields in columns.items():
        remaining = 100
        def budget():
            nonlocal remaining
            remaining -= 1
            return int(remaining <= 0)
        con.set_progress_handler(budget, 1000)
        try:
            obj = con.execute("SELECT type FROM sqlite_master WHERE name=?", (lane,)).fetchone()
            if obj is None or obj[0] != "table":
                rows.append({"lane":lane,"status":"unknown","checked":0,"held":0,"complete":False})
                continue
            # SQLite substr limits result materialization; oversize text is
            # represented by a fixed non-text value, never returned verbatim.
            key, payload, _ = _LANES[lane]
            selected = []
            for field in fields:
                if field == "duration_ms":
                    selected.append(field)
                elif field in {"target","message"}:
                    # These existing integrity rules require a text type only.
                    selected.append(f"CASE WHEN typeof({field})='text' THEN '' ELSE NULL END AS {field}")
                else:
                    length = f"length(CAST({field} AS BLOB))" if field == payload else f"length({field})"
                    bound = MAX_JSON_BYTES if field == payload else 1024
                    selected.append(f"CASE WHEN typeof({field})='text' AND {length}<={bound} "
                                    f"THEN {field} ELSE NULL END AS {field}")
            result = con.execute(
                f"SELECT {','.join(selected)} FROM {lane} LIMIT ?", (limit+1,)).fetchall()
            sample = result[:limit]
            invalid = sum(inspect_record(lane, dict(zip(fields, row)))["usable"] is not True for row in sample)
            complete = len(result) <= limit
            rows.append({"lane":lane,"status":"held" if invalid else "sample_valid",
                         "checked":len(sample),"held":invalid,"complete":complete})
        except (sqlite3.Error, ValueError, TypeError, UnicodeError, RecursionError, OverflowError):
            rows.append({"lane":lane,"status":"unknown","checked":0,"held":0,"complete":False})
        finally:
            con.set_progress_handler(None, 0)
    return {"lanes":rows, "malformed_sample_observed":any(row["held"]>0 for row in rows),
            "all_declared_lanes_checked":all(row["complete"] for row in rows),
            "read_only":True,"automatic_repair":False,"grants_authority":False}
