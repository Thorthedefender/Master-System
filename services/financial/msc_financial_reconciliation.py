"""Bounded review-only reconciliation of explicit statement entries.

This module performs no external access, payment, import or ledger mutation.
Numeric totals are returned as exact base-ten text to preserve precision.
"""
from __future__ import annotations

from hashlib import sha256
import json
import re

MAX_STATEMENT_ROWS = 200
STORAGE_MIN = -(2**63)
STORAGE_MAX = 2**63-1


def integer(value):
    if type(value) is int:
        n=value
    elif type(value) is str and re.fullmatch(r"[+-]?[0-9]{1,19}",value):
        n=int(value)
    else:
        raise ValueError("statement amount must be an exact integer")
    if not STORAGE_MIN <= n <= STORAGE_MAX:
        raise ValueError("statement amount exceeds storage bounds")
    return n


def clean_statement(value: dict) -> dict:
    if type(value) is not dict or set(value)!={"source_kind","currency","opening_minor","closing_minor","rows"}:
        raise ValueError("invalid statement preview shape")
    source=value["source_kind"]
    currency=value["currency"]
    if not isinstance(source,str) or not re.fullmatch(r"[a-z][a-z0-9_]{0,63}",source):
        raise ValueError("invalid statement source kind")
    if not isinstance(currency,str) or not re.fullmatch(r"[A-Z]{3}",currency):
        raise ValueError("invalid statement currency")
    rows=value["rows"]
    if type(rows) is not list or len(rows)>MAX_STATEMENT_ROWS:
        raise ValueError("statement row limit exceeded")
    seen=set(); cleaned=[]
    for row in rows:
        if type(row) is not dict or set(row)!={"source_ref","amount_minor"}:
            raise ValueError("invalid statement row")
        ref=row["source_ref"]
        if not isinstance(ref,str) or not 0<len(ref)<=1000 or ref.strip()!=ref or any(ord(c)<32 for c in ref):
            raise ValueError("invalid statement row reference")
        if ref in seen:
            raise ValueError("duplicate statement reference")
        seen.add(ref)
        cleaned.append({"source_ref":ref,"amount_minor":integer(row["amount_minor"])})
    return {"source_kind":source,"currency":currency,"opening_minor":integer(value["opening_minor"]),
            "closing_minor":integer(value["closing_minor"]),"rows":cleaned}


def project_statement(clean: dict, ledger_rows: list[dict]) -> dict:
    """Compare exact source receipts for the account selected by the caller."""
    by_ref={}
    for row in ledger_rows:
        by_ref.setdefault(row["source_ref"],[]).append(row)
    rows=[]
    for item in clean["rows"]:
        observed=by_ref.get(item["source_ref"],[])
        if not observed:
            status="not_observed_in_selected_account"
        elif len(observed)!=1:
            status="held_ambiguous_receipt"
        elif observed[0]["currency"]!=clean["currency"] or observed[0]["amount_minor"]!=item["amount_minor"]:
            status="held_conflicting_fact"
        elif observed[0]["status"]!="posted":
            status="held_unposted_or_historical"
        else:
            status="matched_posted_receipt"
        rows.append({"source_ref":item["source_ref"],"status":status})
    movement=sum(x["amount_minor"] for x in clean["rows"])
    expected=clean["opening_minor"]+movement
    difference=clean["closing_minor"]-expected
    matched=sum(x["status"]=="matched_posted_receipt" for x in rows)
    held=sum(x["status"].startswith("held_") for x in rows)
    if difference:
        status="held_unbalanced_statement"
    elif not rows:
        status="empty_review_only"
    elif matched==len(rows):
        status="matched_review_only"
    else:
        status="review_required"
    pin=sha256(json.dumps(clean,sort_keys=True,separators=(",",":"),ensure_ascii=True).encode("ascii")).hexdigest()
    return {"status":status,"statement_sha256":pin,"currency":clean["currency"],"input_rows":len(rows),
            "matched":matched,"held":held,"not_observed":len(rows)-matched-held,
            "opening_minor":str(clean["opening_minor"]),"movement_minor":str(movement),
            "expected_closing_minor":str(expected),"reported_closing_minor":str(clean["closing_minor"]),
            "difference_minor":str(difference),"rows":rows,"is_preview":True,
            "ledger_changed":False,"external_action":False}
