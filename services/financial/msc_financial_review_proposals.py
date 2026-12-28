"""Bounded, manually supplied financial review previews; no postings or scheduling."""
from contextlib import closing, contextmanager, nullcontext
from hashlib import sha256
import json
import sqlite3
import re
from pathlib import Path
from services.financial.msc_financial_forecast import forecast_window

MAX_RULES=50
MAX_DATES=24
TRANSACTION_TYPES={"purchase","income","transfer","fee","interest","refund","payment","withdrawal","deposit","adjustment","other"}

def _bounded(value, limit=240):
    return (type(value) is str and 0<len(value)<=limit and value==value.strip()
            and all(ord(ch)>=32 for ch in value))

def _require(*values):
    if not all(_bounded(v) for v in values):
        raise ValueError("explicit bounded review identifiers required")

def _digest(value):
    return sha256(json.dumps(value,sort_keys=True,separators=(",",":"),ensure_ascii=True).encode("ascii")).hexdigest()

@contextmanager
def _read(db_path):
    uri=Path(db_path).absolute().as_uri()+"?mode=ro"
    with closing(sqlite3.connect(uri,uri=True,timeout=.5)) as c:
        c.row_factory=sqlite3.Row
        c.execute("PRAGMA query_only=ON")
        c.execute("BEGIN")
        yield c

def preview_classification(db_path, *, person_id, transaction_id, expected_updated_at, rules, _connection=None):
    """Inspect one selected transaction with exact owner-supplied merchant/type rules."""
    _require(person_id,transaction_id,expected_updated_at)
    if type(rules) is not list or not 1<=len(rules)<=MAX_RULES:
        raise ValueError("bounded explicit classification rules required")
    fields={"rule_id","merchant_id","transaction_type","category_id"}
    ids=set()
    for rule in rules:
        if (type(rule) is not dict or set(rule)!=fields or not all(_bounded(v) for v in rule.values())
                or rule["transaction_type"] not in TRANSACTION_TYPES or rule["rule_id"] in ids):
            raise ValueError("invalid or duplicate classification rule")
        ids.add(rule["rule_id"])
    def result(status,reason,category=None,pin=None):
        return {"status":status,"reason":reason,"proposed_category_id":category,"review_sha256":pin,
                "read_only":True,"applied":False,"payment_performed":False,"authority_verified":False}
    if _connection is not None and not _connection.in_transaction:
        raise ValueError("classification review requires an active snapshot")
    try:
        with (_read(db_path) if _connection is None else nullcontext(_connection)) as c:
            row=c.execute("SELECT t.*,a.status AS account_status,a.currency AS account_currency "
                "FROM transactions t JOIN accounts a ON a.account_id=t.account_id "
                "WHERE t.transaction_id=? AND a.person_id=?",(transaction_id,person_id)).fetchone()
            if row is None or row["status"]!="posted" or row["account_status"]!="active":
                return result("held","selected_record_unavailable")
            if row["updated_at"]!=expected_updated_at:
                return result("held","revision_changed")
            if (not _bounded(row["source_kind"]) or not _bounded(row["source_ref"],1000)
                    or type(row["amount_minor"]) is not int or row["currency"]!=row["account_currency"]
                    or type(row["metadata_json"]) is not str or len(row["metadata_json"])>250000):
                return result("held","source_unavailable")
            try:
                if type(json.loads(row["metadata_json"])) is not dict:
                    return result("held","source_unavailable")
                json.dumps(dict(row),allow_nan=False)
            except (ValueError,TypeError,RecursionError):
                return result("held","source_unavailable")
            matches=[r for r in rules if (r["merchant_id"],r["transaction_type"])==(row["merchant_id"],row["transaction_type"])]
            if not matches:
                return result("no_match","no_explicit_matching_rule")
            if c.execute("SELECT 1 FROM merchants WHERE merchant_id=?",(row["merchant_id"],)).fetchone() is None:
                return result("held","merchant_unavailable")
            categories={r["category_id"] for r in matches}
            if len(categories)!=1:
                return result("held","conflicting_rules")
            category=next(iter(categories))
            cat=c.execute("SELECT category_id,status,updated_at FROM categories WHERE category_id=?",(category,)).fetchone()
            if cat is None or cat["status"]!="active" or not _bounded(cat["updated_at"]):
                return result("held","category_unavailable")
            if row["category_id"]==category:
                return result("no_change","category_already_recorded")
            pin=_digest({"schema":"MSC-CLASSIFICATION-PREVIEW-1.0","person_id":person_id,
                         "transaction":dict(row),"category":dict(cat),
                         "rules":sorted(rules,key=lambda r:r["rule_id"])})
            return result("review_required","explicit_rule_match",category,pin)
    except sqlite3.Error:
        return result("held","selected_record_unavailable")

def preview_recurring(db_path, *, person_id, obligation_id, expected_updated_at, dates, currency, _connection=None):
    """Preview only explicitly enumerated proposed dates; no recurrence is inferred."""
    _require(person_id,obligation_id,expected_updated_at)
    if type(currency) is not str or not re.fullmatch(r"[A-Z]{3}",currency):
        raise ValueError("explicit currency required")
    if type(dates) is not list or not 1<=len(dates)<=MAX_DATES:
        raise ValueError("bounded explicit occurrence dates required")
    parsed=[forecast_window(date,date)[0] for date in dates]
    if parsed!=sorted(set(parsed)) or (parsed[-1]-parsed[0]).days>366:
        raise ValueError("distinct ascending occurrence dates within 366 days required")
    def result(status,reason,occurrences=(),total=None,pin=None):
        return {"status":status,"reason":reason,"occurrences":list(occurrences),"proposed_total_minor":total,
                "review_sha256":pin,"read_only":True,"scheduled":False,"payment_performed":False,
                "authority_verified":False,"forecast_is_complete":False}
    if _connection is not None and not _connection.in_transaction:
        raise ValueError("recurring review requires an active snapshot")
    try:
        with (_read(db_path) if _connection is None else nullcontext(_connection)) as c:
            row=c.execute("SELECT obligation_id,updated_at,status,currency,amount_minor,next_due_at,"
                          "source_kind,source_ref,obligation_type,account_id FROM obligations "
                          "WHERE obligation_id=? AND person_id=?",(obligation_id,person_id)).fetchone()
            if row is None or row["status"]!="active" or row["currency"]!=currency:
                return result("held","selected_record_unavailable")
            if row["updated_at"]!=expected_updated_at:
                return result("held","revision_changed")
            if row["account_id"] is not None:
                a=c.execute("SELECT person_id,currency,status FROM accounts WHERE account_id=?",(row["account_id"],)).fetchone()
                if a is None or a["person_id"]!=person_id or a["currency"]!=currency or a["status"]!="active":
                    return result("held","selected_record_unavailable")
            if (not _bounded(row["source_kind"]) or not _bounded(row["source_ref"],1000) or
                len(c.execute("SELECT 1 FROM obligations WHERE person_id=? AND status='active' "
                    "AND source_kind=? AND source_ref=? LIMIT 2",(person_id,row["source_kind"],row["source_ref"])).fetchall())!=1):
                return result("held","ambiguous_or_missing_source")
            if row["next_due_at"]!=dates[0]:
                return result("held","first_date_must_match_recorded_due_date")
            amount=row["amount_minor"]
            if (type(amount) is not int or not 0<=amount<=2**63-1 or
                row["obligation_type"] not in {"bill","subscription","debt_payment","income"}):
                return result("held","recorded_amount_or_direction_unavailable")
            direction="income" if row["obligation_type"]=="income" else "expense"
            occurrences=[{"date":date,"amount_minor":str(amount),"currency":currency,"direction":direction} for date in dates]
            pin=_digest({"schema":"MSC-RECURRING-PREVIEW-1.0","person_id":person_id,
                         "obligation":dict(row),"explicit_dates":dates})
            return result("review_required","explicit_dates_only",occurrences,str(amount*len(dates)),pin)
    except sqlite3.Error:
        return result("held","selected_record_unavailable")
