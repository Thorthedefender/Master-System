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


def _recorded_amount_valid(value):
    return type(value) is int and STORAGE_MIN <= value <= STORAGE_MAX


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
        elif not _recorded_amount_valid(observed[0]["amount_minor"]):
            status="held_invalid_recorded_amount"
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


def project_transfer_pair(debit: dict, credit: dict, *, max_days: int = 3) -> dict:
    """Manual review of two existing transfer records, never a payment action."""
    from datetime import date, datetime
    if type(max_days) is not int or not 0 <= max_days <= 7:
        raise ValueError("transfer date review window outside supported bounds")
    values=(debit,credit)
    if any(not isinstance(x,dict) for x in values):
        raise ValueError("transfer review requires two records")
    def day(value):
        if not isinstance(value,str) or not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}(?:[T ][0-9]{2}:[0-9]{2}(?::[0-9]{2}(?:\.[0-9]{1,6})?)?(?:Z|[+-](?:[01][0-9]|2[0-3]):[0-5][0-9])?)?",value):
            raise ValueError("transaction date unavailable")
        # Use recorded calendar-day precision, not timezone conversion.
        if len(value)==10:
            return date.fromisoformat(value)
        return datetime.fromisoformat(value).date()
    debit_minor=debit["amount_minor"]
    credit_minor=credit["amount_minor"]
    reason=None
    if not all(_recorded_amount_valid(x) for x in (debit_minor,credit_minor)):
        reason="invalid_recorded_amount"
    elif debit["transaction_id"]==credit["transaction_id"] or debit["account_id"]==credit["account_id"]:
        reason="distinct_accounts_required"
    elif any(x["status"]!="posted" or x["transaction_type"]!="transfer" for x in values):
        reason="posted_transfer_records_required"
    elif debit["currency"]!=credit["currency"]:
        reason="currency_conversion_not_proven"
    elif not debit_minor<0 or not credit_minor>0:
        reason="opposite_signed_amounts_required"
    elif debit_minor+credit_minor!=0:
        reason="partial_or_conflicting_amount"
    else:
        try:
            delta=abs((day(debit["occurred_at"])-day(credit["occurred_at"])).days)
            if delta>max_days:
                reason="outside_review_date_window"
        except ValueError:
            reason="transaction_date_unavailable"
    receipt=sha256(json.dumps({"debit":debit,"credit":credit,"max_days":max_days},
        sort_keys=True,separators=(",",":"),ensure_ascii=True).encode("ascii")).hexdigest()
    return {"status":"ready_for_review" if reason is None else "held","reason":reason,
            "review_sha256":receipt,"is_preview":True,"ledger_changed":False,"payment_performed":False,
            "external_action":False}
