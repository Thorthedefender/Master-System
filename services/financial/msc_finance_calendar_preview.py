"""Local read-only obligation/calendar link review; no candidate or event creation.

This store-level projection is not an authorization decision. A native review
handler must establish permission and recheck revisions before any future write.
"""
from __future__ import annotations

from contextlib import closing
import hashlib
import json
import re
import sqlite3

from services.financial.msc_financial_forecast import forecast_window
from services.calendar.msc_calendar_temporal import calendar_zone

def preview_obligation_link(financial_store, calendar_store, *, person_id: str,
                            obligation_id: str, calendar_id: str,
                            expected_obligation_revision: str,
                            expected_review_sha256: str | None = None) -> dict:
    for value in (person_id,obligation_id,calendar_id,expected_obligation_revision):
        if type(value) is not str or not value.strip() or len(value)>240:
            raise ValueError("explicit bounded link review identity required")

    if expected_review_sha256 is not None and (
            type(expected_review_sha256) is not str
            or not re.fullmatch(r"[0-9a-f]{64}",expected_review_sha256)):
        raise ValueError("invalid link review digest")

    def held(reason):
        return {"status":"held","reason":reason,"read_only":True,
                "candidate_created":False,"event_created":False,"payment_performed":False}

    def read(store, sql, params):
        uri=store.db_path.absolute().as_uri()+"?mode=ro"
        with closing(sqlite3.connect(uri,uri=True,timeout=.5)) as c:
            c.row_factory=sqlite3.Row
            c.execute("PRAGMA query_only=ON")
            row=c.execute(sql,params).fetchone()
            return dict(row) if row is not None else None

    try:
        obligation=read(financial_store,
            "SELECT o.obligation_id,o.status,o.next_due_at,o.obligation_type,o.updated_at,"
            "o.source_kind,o.source_ref,(SELECT COUNT(*) FROM obligations AS other "
            "WHERE other.person_id=o.person_id AND other.status='active' "
            "AND other.source_kind=o.source_kind AND other.source_ref=o.source_ref) AS source_count "
            "FROM obligations AS o WHERE o.obligation_id=? AND o.person_id=?",
            (obligation_id,person_id))
        calendar=read(calendar_store,
            "SELECT calendar_id,status,timezone,updated_at FROM calendars "
            "WHERE calendar_id=? AND person_id=?",(calendar_id,person_id))
    except sqlite3.Error:
        return held("selected_records_unavailable")
    # Same unavailable receipt for missing and foreign rows.
    if obligation is None or calendar is None:
        return held("selected_records_unavailable")
    if obligation["status"]!="active" or calendar["status"]!="active":
        return held("selected_records_inactive")
    if obligation["updated_at"]!=expected_obligation_revision:
        return held("obligation_revision_changed")
    kind,ref=obligation["source_kind"],obligation["source_ref"]
    if (type(kind) is not str or not kind.strip() or kind!=kind.strip()
            or type(ref) is not str or not ref.strip() or ref!=ref.strip() or len(ref)>1000):
        return held("source_reference_unavailable")
    if obligation["source_count"]!=1:
        return held("ambiguous_source_reference")
    revision=calendar["updated_at"]
    if type(revision) is not str or not revision.strip() or revision!=revision.strip() or len(revision)>240:
        return held("calendar_revision_unavailable")
    try:
        due=forecast_window(obligation["next_due_at"],obligation["next_due_at"])[0].isoformat()
        calendar_zone(calendar["timezone"])
    except (ValueError,TypeError,KeyError):
        return held("date_or_calendar_zone_unavailable")
    facts={"person_id":person_id,"obligation_id":obligation_id,
           "obligation_revision":obligation["updated_at"],"calendar_id":calendar_id,
           "calendar_revision":calendar["updated_at"],"start_at":due,
           "timezone":calendar["timezone"],"all_day":True,
           "title":"Recorded obligation due","source_kind":"financial_obligation_review"}
    # No payee, amount, account identifier, or financial source content.
    # Version the review binding and bind the internal provenance too. A
    # revision alone cannot identify a changed legacy source. The source
    # fields are never returned as part of the review projection.
    binding=["finance-calendar-read-review-v2",facts,kind,ref]
    proof=hashlib.sha256(json.dumps(binding,sort_keys=True,separators=(",",":")).encode()).hexdigest()
    if expected_review_sha256 is not None and expected_review_sha256!=proof:
        return held("link_review_changed")
    return {"status":"review_required","preview":facts,"review_sha256":proof,
            "read_only":True,"candidate_created":False,"event_created":False,
            "payment_performed":False,"authority_verified":False,
            "prior_review_matches":expected_review_sha256 is not None,
            "cross_store_atomic":False}
