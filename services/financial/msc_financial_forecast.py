"""Read-only arithmetic over explicitly recorded obligations, not bank actions."""
from __future__ import annotations

import datetime as dt
import re

MAX_ROWS = 500

def forecast_window(start: str, end: str) -> tuple[dt.date, dt.date]:
    def date(value):
        if type(value) is not str or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
            raise ValueError("date-only review boundary required")
        return dt.date.fromisoformat(value)
    first, last = date(start), date(end)
    if not 0 <= (last-first).days <= 366:
        raise ValueError("review window must be no longer than 366 days")
    return first, last

def project_due_dates(rows, *, start, end, currency):
    first, last = forecast_window(start, end)
    if len(rows) > MAX_ROWS:
        return {"status":"held", "reason":"source_limit_exceeded", "forecast":None,
                "read_only":True, "payment_performed":False}
    def source_key(row):
        kind,ref=row["source_kind"],row["source_ref"]
        if (type(kind) is not str or not kind.strip() or kind!=kind.strip()
                or type(ref) is not str or not ref.strip() or ref!=ref.strip() or len(ref)>1000):
            return None
        return kind,ref
    # A selected historical duplicate is uncertain even if the rows disagree
    # on due date. Do not choose a winner or count either in known totals.
    counts={}
    for row in rows:
        key=source_key(row)
        if key is not None:
            counts[key]=counts.get(key,0)+1
    income = expense = 0
    facts, unknown = [], []
    for row in rows:
        ref = row["obligation_id"]
        key=source_key(row)
        if key is None:
            unknown.append({"obligation_id":ref,"reason":"source_reference_unavailable"})
            continue
        if counts[key]!=1:
            unknown.append({"obligation_id":ref,"reason":"ambiguous_source_reference"})
            continue
        try:
            due = forecast_window(row["next_due_at"],row["next_due_at"])[0]
        except (ValueError,TypeError):
            unknown.append({"obligation_id":ref,"reason":"due_date_unknown"})
            continue
        if not first <= due <= last:
            continue
        amount = row["amount_minor"]
        if type(amount) is not int or not 0 <= amount <= 2**63-1:
            unknown.append({"obligation_id":ref,"reason":"amount_unknown_or_invalid"})
            continue
        kind=row["obligation_type"]
        if kind not in {"bill","subscription","debt_payment","income"}:
            unknown.append({"obligation_id":ref,"reason":"direction_unknown"})
            continue
        if kind=="income":
            income+=amount
        else:
            expense+=amount
        facts.append({"obligation_id":ref,"next_due_at":due.isoformat(),
                      "amount_minor":str(amount),"obligation_type":kind,
                      "source_kind":row["source_kind"],"source_ref":row["source_ref"],
                      "cadence":row["cadence"]})
    return {"status":"review_required" if unknown else "recorded_due_dates_only",
            "currency":currency,"start":start,"end":end,
            "known_income_minor":str(income),"known_expense_minor":str(expense),
            "known_net_minor":str(income-expense),"recorded_due_dates":facts,
            "unknowns":unknown,"complete_forecast":False,
            "assumptions":["Recorded next due date only; no inferred recurring occurrences.",
                           "Recorded amounts are not evidence of actual payment or income.",
                           "No starting balances, pending ledger entries, or currency conversions included."],
            "read_only":True,"payment_performed":False}
