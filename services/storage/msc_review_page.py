"""Bounded deterministic read-page contract for already scoped observations."""
import hashlib
import json
import re

MAX_REVIEW_ROWS=500

def validate_page(person_id,limit,offset,snapshot):
    if type(person_id) is not str or not person_id.strip() or len(person_id)>240:
        raise ValueError("selected_scope_required")
    if type(limit) is not int or not 1<=limit<=100:
        raise ValueError("invalid_page_limit")
    if type(offset) is not int or not 0<=offset<=MAX_REVIEW_ROWS:
        raise ValueError("invalid_page_offset")
    if snapshot is not None and (type(snapshot) is not str or not re.fullmatch(r"[0-9a-f]{64}",snapshot)):
        raise ValueError("invalid_review_snapshot")
    if offset and snapshot is None:
        raise ValueError("review_snapshot_required")

def project_page(rows, *, scope, limit, offset, snapshot):
    def held(reason):
        return {"status":"held","reason":reason,"items":[],"total":None,
                "snapshot":None,"next_offset":None,"read_only":True}
    if len(rows)>MAX_REVIEW_ROWS:
        return held("review_row_limit_exceeded")
    actual=hashlib.sha256(json.dumps([scope,rows],sort_keys=True,separators=(",",":"),
                                     allow_nan=False).encode()).hexdigest()
    if snapshot is not None and snapshot!=actual:
        return held("review_snapshot_changed")
    if offset>len(rows):
        return held("review_offset_unavailable")
    end=min(offset+limit,len(rows))
    # Revision participates in snapshot validation but is not exposed by the page.
    items=[{k:v for k,v in row.items() if k!="updated_at"} for row in rows[offset:end]]
    return {"status":"available","items":items,"total":len(rows),"snapshot":actual,
            "next_offset":end if end<len(rows) else None,"read_only":True}
