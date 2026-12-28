"""Provenance-first durable Financial Node store for MSC.

Money is stored in integer minor units. Imported facts always retain their
source kind/reference. Corrections supersede prior rows rather than rewriting
financial history in place.
"""
from __future__ import annotations

import datetime
import json
import re
import uuid
import sqlite3
from contextlib import closing
from pathlib import Path
from typing import Any

from services.storage.msc_sqlite import durable_connect
from services.financial.msc_financial_forecast import forecast_window, project_due_dates, MAX_ROWS
from services.financial.msc_financial_balance_review import select_observation, MAX_BALANCE_OBSERVATIONS
from services.financial.msc_financial_reconciliation import clean_statement, project_statement, project_transfer_pair
from services.storage.msc_ingest_candidates import (
    ensure_ingest_candidate_schema,
    ingest_candidate_counts,
    list_ingest_candidates,
    register_ingest_candidate as register_native_ingest_candidate,
    retire_ingest_candidate as retire_native_ingest_candidate,
    review_ingest_candidate as review_native_ingest_candidate,
    set_ingest_candidate_status as set_native_ingest_candidate_status,
)


SCHEMA = "MSC-FINANCIAL-NODE-1.0"
ACCOUNT_TYPES = {
    "checking", "savings", "cash", "credit_card", "loan", "investment",
    "retirement", "asset", "liability", "other",
}
TRANSACTION_TYPES = {
    "purchase", "income", "transfer", "fee", "interest", "refund",
    "payment", "withdrawal", "deposit", "adjustment", "other",
}
TRANSACTION_STATUSES = {"pending", "posted", "superseded", "rejected"}
ACCOUNT_STATUSES = {"active", "closed", "archived"}
OBLIGATION_TYPES = {"bill", "subscription", "debt_payment", "income", "other"}
OBLIGATION_STATUSES = {"active", "paused", "ended"}
CURRENCY_RE = re.compile(r"^[A-Z]{3}$")


def now() -> str:
    return datetime.datetime.now(datetime.timezone.utc).isoformat()


def _currency(value: str) -> str:
    code = str(value or "").strip().upper()
    if not CURRENCY_RE.match(code):
        raise ValueError("currency must be a three-letter ISO-style code")
    return code


def _minor(value: Any, name: str = "amount_minor") -> int:
    # Keep exact integers and explicit integer strings for existing imports;
    # never infer an integer from a float, Decimal fraction or arbitrary object.
    if type(value) is int:
        amount = value
    elif type(value) is str and re.fullmatch(r"[+-]?[0-9]{1,19}", value.strip()):
        amount = int(value.strip())
    else:
        raise ValueError(f"{name} must be an integer minor-unit amount")
    if not -(2**63) <= amount <= 2**63-1:
        raise ValueError(f"{name} must be an integer minor-unit amount within storage bounds")
    return amount


class FinancialStore:
    def __init__(self, db_path: Path | str):
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init()
        ensure_ingest_candidate_schema(self.connect)

    def connect(self):
        return durable_connect(self.db_path)

    def _init(self) -> None:
        with self.connect() as c:
            c.executescript(
                """
                CREATE TABLE IF NOT EXISTS institutions (
                    institution_id TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    institution_type TEXT NOT NULL,
                    status TEXT NOT NULL,
                    metadata_json TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS accounts (
                    account_id TEXT PRIMARY KEY,
                    person_id TEXT NOT NULL,
                    institution_id TEXT,
                    name TEXT NOT NULL,
                    account_type TEXT NOT NULL,
                    currency TEXT NOT NULL,
                    status TEXT NOT NULL,
                    external_ref TEXT,
                    metadata_json TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    FOREIGN KEY(institution_id) REFERENCES institutions(institution_id)
                );
                CREATE INDEX IF NOT EXISTS idx_financial_accounts_person
                    ON accounts(person_id,status,name);

                CREATE TABLE IF NOT EXISTS merchants (
                    merchant_id TEXT PRIMARY KEY,
                    canonical_name TEXT NOT NULL,
                    normalized_name TEXT NOT NULL,
                    metadata_json TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );
                CREATE UNIQUE INDEX IF NOT EXISTS idx_financial_merchant_normalized
                    ON merchants(normalized_name);

                CREATE TABLE IF NOT EXISTS categories (
                    category_id TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    parent_id TEXT,
                    status TEXT NOT NULL,
                    metadata_json TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    FOREIGN KEY(parent_id) REFERENCES categories(category_id)
                );

                CREATE TABLE IF NOT EXISTS transactions (
                    transaction_id TEXT PRIMARY KEY,
                    account_id TEXT NOT NULL,
                    occurred_at TEXT NOT NULL,
                    posted_at TEXT,
                    amount_minor INTEGER NOT NULL,
                    currency TEXT NOT NULL,
                    description TEXT NOT NULL,
                    merchant_id TEXT,
                    category_id TEXT,
                    transaction_type TEXT NOT NULL,
                    status TEXT NOT NULL,
                    source_kind TEXT NOT NULL,
                    source_ref TEXT NOT NULL,
                    source_sha256 TEXT,
                    confidence REAL NOT NULL,
                    metadata_json TEXT NOT NULL,
                    supersedes_id TEXT,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    FOREIGN KEY(account_id) REFERENCES accounts(account_id),
                    FOREIGN KEY(merchant_id) REFERENCES merchants(merchant_id),
                    FOREIGN KEY(category_id) REFERENCES categories(category_id),
                    FOREIGN KEY(supersedes_id) REFERENCES transactions(transaction_id)
                );
                CREATE UNIQUE INDEX IF NOT EXISTS idx_financial_transaction_source
                    ON transactions(source_kind,source_ref)
                    WHERE status!='superseded';
                CREATE INDEX IF NOT EXISTS idx_financial_transaction_account_time
                    ON transactions(account_id,occurred_at DESC);
                CREATE INDEX IF NOT EXISTS idx_financial_transaction_category
                    ON transactions(category_id,occurred_at DESC);

                CREATE TABLE IF NOT EXISTS balance_snapshots (
                    snapshot_id TEXT PRIMARY KEY,
                    account_id TEXT NOT NULL,
                    balance_minor INTEGER NOT NULL,
                    available_minor INTEGER,
                    currency TEXT NOT NULL,
                    observed_at TEXT NOT NULL,
                    source_kind TEXT NOT NULL,
                    source_ref TEXT NOT NULL,
                    source_sha256 TEXT,
                    metadata_json TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    FOREIGN KEY(account_id) REFERENCES accounts(account_id)
                );
                CREATE UNIQUE INDEX IF NOT EXISTS idx_financial_balance_source
                    ON balance_snapshots(source_kind,source_ref);
                CREATE INDEX IF NOT EXISTS idx_financial_balance_account_time
                    ON balance_snapshots(account_id,observed_at DESC);

                CREATE TABLE IF NOT EXISTS obligations (
                    obligation_id TEXT PRIMARY KEY,
                    person_id TEXT NOT NULL,
                    account_id TEXT,
                    payee TEXT NOT NULL,
                    obligation_type TEXT NOT NULL,
                    amount_minor INTEGER,
                    currency TEXT NOT NULL,
                    cadence TEXT,
                    next_due_at TEXT,
                    status TEXT NOT NULL,
                    source_kind TEXT NOT NULL,
                    source_ref TEXT NOT NULL,
                    metadata_json TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    FOREIGN KEY(account_id) REFERENCES accounts(account_id)
                );
                CREATE INDEX IF NOT EXISTS idx_financial_obligation_person_due
                    ON obligations(person_id,status,next_due_at);

                CREATE TABLE IF NOT EXISTS recurring_proposals (
                    proposal_id TEXT PRIMARY KEY,
                    person_id TEXT NOT NULL,
                    obligation_id TEXT NOT NULL,
                    source_updated_at TEXT NOT NULL,
                    review_sha256 TEXT NOT NULL,
                    dates_json TEXT NOT NULL,
                    occurrences_json TEXT NOT NULL,
                    currency TEXT NOT NULL,
                    proposed_total_minor TEXT NOT NULL,
                    status TEXT NOT NULL CHECK(status='draft'),
                    actor TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    FOREIGN KEY(obligation_id) REFERENCES obligations(obligation_id)
                );
                CREATE INDEX IF NOT EXISTS idx_recurring_proposal_person
                    ON recurring_proposals(person_id,proposal_id);

                CREATE TABLE IF NOT EXISTS budgets (
                    budget_id TEXT PRIMARY KEY,
                    person_id TEXT NOT NULL,
                    category_id TEXT,
                    period TEXT NOT NULL,
                    amount_minor INTEGER NOT NULL,
                    currency TEXT NOT NULL,
                    status TEXT NOT NULL,
                    metadata_json TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    FOREIGN KEY(category_id) REFERENCES categories(category_id)
                );

                CREATE TABLE IF NOT EXISTS goals (
                    goal_id TEXT PRIMARY KEY,
                    person_id TEXT NOT NULL,
                    title TEXT NOT NULL,
                    target_minor INTEGER,
                    currency TEXT NOT NULL,
                    target_at TEXT,
                    status TEXT NOT NULL,
                    metadata_json TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS financial_events (
                    seq INTEGER PRIMARY KEY AUTOINCREMENT,
                    event_id TEXT NOT NULL UNIQUE,
                    event_type TEXT NOT NULL,
                    entity_type TEXT NOT NULL,
                    entity_id TEXT NOT NULL,
                    actor TEXT NOT NULL,
                    payload_json TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_financial_events_entity
                    ON financial_events(entity_type,entity_id,seq DESC);
                """
            )

    @staticmethod
    def _decode(raw: str) -> Any:
        try:
            return json.loads(raw)
        except Exception:
            return {}

    @staticmethod
    def _normalize_name(value: str) -> str:
        return " ".join(str(value or "").casefold().split())[:300]

    def _event(
        self,
        c,
        event_type: str,
        entity_type: str,
        entity_id: str,
        *,
        actor: str,
        payload: dict[str, Any] | None = None,
    ) -> None:
        c.execute(
            """
            INSERT INTO financial_events(
                event_id,event_type,entity_type,entity_id,actor,payload_json,created_at
            ) VALUES(?,?,?,?,?,?,?)
            """,
            (
                "fin-event-" + uuid.uuid4().hex,
                event_type,
                entity_type,
                entity_id,
                str(actor or "system")[:200],
                json.dumps(payload or {}, sort_keys=True, default=str),
                now(),
            ),
        )

    def create_institution(
        self,
        name: str,
        institution_type: str = "financial_institution",
        *,
        metadata: dict[str, Any] | None = None,
        actor: str = "owner",
    ) -> dict[str, Any]:
        name = str(name or "").strip()
        if not name:
            raise ValueError("institution name is required")
        institution_id = "fin-inst-" + uuid.uuid4().hex
        ts = now()
        with self.connect() as c:
            c.execute(
                "INSERT INTO institutions VALUES(?,?,?,?,?,?,?)",
                (
                    institution_id,
                    name[:300],
                    str(institution_type or "financial_institution")[:80],
                    "active",
                    json.dumps(metadata or {}, sort_keys=True, default=str),
                    ts,
                    ts,
                ),
            )
            self._event(
                c, "INSTITUTION_CREATED", "institution", institution_id,
                actor=actor, payload={"name": name[:300]},
            )
        return self.get_institution(institution_id)

    def get_institution(self, institution_id: str) -> dict[str, Any]:
        with self.connect() as c:
            row = c.execute(
                "SELECT * FROM institutions WHERE institution_id=?",
                (institution_id,),
            ).fetchone()
            if row is None:
                raise KeyError(institution_id)
        item = dict(row)
        item["metadata"] = self._decode(item.pop("metadata_json"))
        return item

    def create_account(
        self,
        *,
        person_id: str,
        name: str,
        account_type: str,
        currency: str,
        institution_id: str | None = None,
        external_ref: str | None = None,
        metadata: dict[str, Any] | None = None,
        actor: str = "owner",
    ) -> dict[str, Any]:
        person_id = str(person_id or "").strip()
        name = str(name or "").strip()
        account_type = str(account_type or "").strip().lower()
        if not person_id or not name:
            raise ValueError("person_id and account name are required")
        if account_type not in ACCOUNT_TYPES:
            raise ValueError("unsupported account_type")
        currency = _currency(currency)
        account_id = "fin-acct-" + uuid.uuid4().hex
        ts = now()
        with self.connect() as c:
            if institution_id and c.execute(
                "SELECT 1 FROM institutions WHERE institution_id=?",
                (institution_id,),
            ).fetchone() is None:
                raise KeyError(institution_id)
            c.execute(
                """
                INSERT INTO accounts(
                    account_id,person_id,institution_id,name,account_type,currency,
                    status,external_ref,metadata_json,created_at,updated_at
                ) VALUES(?,?,?,?,?,?,?,?,?,?,?)
                """,
                (
                    account_id, person_id, institution_id, name[:300],
                    account_type, currency, "active",
                    str(external_ref)[:300] if external_ref else None,
                    json.dumps(metadata or {}, sort_keys=True, default=str),
                    ts, ts,
                ),
            )
            self._event(
                c, "ACCOUNT_CREATED", "account", account_id,
                actor=actor,
                payload={"person_id": person_id, "account_type": account_type},
            )
        return self.get_account(account_id)

    def get_account(self, account_id: str) -> dict[str, Any]:
        with self.connect() as c:
            row = c.execute(
                "SELECT * FROM accounts WHERE account_id=?",
                (account_id,),
            ).fetchone()
            if row is None:
                raise KeyError(account_id)
        item = dict(row)
        item["metadata"] = self._decode(item.pop("metadata_json"))
        return item

    def upsert_merchant(
        self,
        name: str,
        *,
        metadata: dict[str, Any] | None = None,
        actor: str = "system",
    ) -> dict[str, Any]:
        canonical = str(name or "").strip()
        normalized = self._normalize_name(canonical)
        if not normalized:
            raise ValueError("merchant name is required")
        ts = now()
        with self.connect() as c:
            row = c.execute(
                "SELECT * FROM merchants WHERE normalized_name=?",
                (normalized,),
            ).fetchone()
            if row is None:
                merchant_id = "fin-merchant-" + uuid.uuid4().hex
                c.execute(
                    "INSERT INTO merchants VALUES(?,?,?,?,?,?)",
                    (
                        merchant_id, canonical[:300], normalized,
                        json.dumps(metadata or {}, sort_keys=True, default=str),
                        ts, ts,
                    ),
                )
                self._event(
                    c, "MERCHANT_CREATED", "merchant", merchant_id,
                    actor=actor, payload={"canonical_name": canonical[:300]},
                )
                row = c.execute(
                    "SELECT * FROM merchants WHERE merchant_id=?",
                    (merchant_id,),
                ).fetchone()
        item = dict(row)
        item["metadata"] = self._decode(item.pop("metadata_json"))
        return item

    def create_category(
        self,
        name: str,
        *,
        parent_id: str | None = None,
        metadata: dict[str, Any] | None = None,
        actor: str = "owner",
    ) -> dict[str, Any]:
        name = str(name or "").strip()
        if not name:
            raise ValueError("category name is required")
        category_id = "fin-category-" + uuid.uuid4().hex
        ts = now()
        with self.connect() as c:
            if parent_id and c.execute(
                "SELECT 1 FROM categories WHERE category_id=?",
                (parent_id,),
            ).fetchone() is None:
                raise KeyError(parent_id)
            c.execute(
                "INSERT INTO categories VALUES(?,?,?,?,?,?,?)",
                (
                    category_id, name[:240], parent_id, "active",
                    json.dumps(metadata or {}, sort_keys=True, default=str),
                    ts, ts,
                ),
            )
            self._event(
                c, "CATEGORY_CREATED", "category", category_id,
                actor=actor, payload={"name": name[:240]},
            )
            row = c.execute(
                "SELECT * FROM categories WHERE category_id=?",
                (category_id,),
            ).fetchone()
        item = dict(row)
        item["metadata"] = self._decode(item.pop("metadata_json"))
        return item

    def add_transaction(
        self,
        *,
        account_id: str,
        occurred_at: str,
        amount_minor: int,
        currency: str,
        description: str,
        transaction_type: str,
        source_kind: str,
        source_ref: str,
        posted_at: str | None = None,
        merchant_id: str | None = None,
        category_id: str | None = None,
        status: str = "posted",
        source_sha256: str | None = None,
        confidence: float = 1.0,
        metadata: dict[str, Any] | None = None,
        supersedes_id: str | None = None,
        actor: str = "system",
    ) -> dict[str, Any]:
        occurred_at = str(occurred_at or "").strip()
        description = str(description or "").strip()
        transaction_type = str(transaction_type or "").strip().lower()
        status = str(status or "").strip().lower()
        source_kind = str(source_kind or "").strip().lower()
        source_ref = str(source_ref or "").strip()
        if not occurred_at or not description or not source_kind or not source_ref:
            raise ValueError(
                "occurred_at, description, source_kind, and source_ref are required"
            )
        if len(source_ref)>1000:
            raise ValueError("financial source reference exceeds storage bound")
        if transaction_type not in TRANSACTION_TYPES:
            raise ValueError("unsupported transaction_type")
        if status not in TRANSACTION_STATUSES:
            raise ValueError("unsupported transaction status")
        amount_minor = _minor(amount_minor)
        currency = _currency(currency)
        confidence = float(confidence)
        if not 0 <= confidence <= 1:
            raise ValueError("confidence must be between 0 and 1")
        transaction_id = "fin-txn-" + uuid.uuid4().hex
        ts = now()

        with self.connect() as c:
            c.execute("BEGIN IMMEDIATE")
            account = c.execute(
                "SELECT currency FROM accounts WHERE account_id=?",
                (account_id,),
            ).fetchone()
            if account is None:
                raise KeyError(account_id)
            if str(account["currency"]) != currency:
                raise ValueError("transaction currency must match account currency")
            if merchant_id and c.execute(
                "SELECT 1 FROM merchants WHERE merchant_id=?",
                (merchant_id,),
            ).fetchone() is None:
                raise KeyError(merchant_id)
            if category_id and c.execute(
                "SELECT 1 FROM categories WHERE category_id=?",
                (category_id,),
            ).fetchone() is None:
                raise KeyError(category_id)
            existing = c.execute(
                """
                SELECT * FROM transactions
                WHERE source_kind=? AND source_ref=? AND status!='superseded'
                """,
                (source_kind, source_ref),
            ).fetchone()
            if existing is not None:
                required = {"account_id":account_id, "occurred_at":occurred_at,
                    "amount_minor":amount_minor, "currency":currency, "description":description[:1000],
                    "transaction_type":transaction_type,"status":status,"supersedes_id":supersedes_id}
                # Legacy source replays can omit enrichment fields. Omission
                # preserves the stored evidence; a supplied conflicting value
                # requires separate review and is never an update.
                optional = {"posted_at":str(posted_at).strip() if posted_at else None,
                    "merchant_id":merchant_id,"category_id":category_id,
                    "source_sha256":str(source_sha256).lower()[:128] if source_sha256 else None,
                    "metadata_json":json.dumps(metadata,sort_keys=True,default=str) if metadata is not None else None}
                if (any(existing[key]!=value for key,value in required.items())
                        or any(value is not None and existing[key]!=value for key,value in optional.items())):
                    raise ValueError("financial transaction source conflict; review required")
                item = dict(existing)
                item["metadata"] = self._decode(item.pop("metadata_json"))
                item["deduplicated"] = True
                return item
            if c.execute(
                "SELECT 1 FROM transactions WHERE source_kind=? AND source_ref=? AND status='superseded' LIMIT 1",
                (source_kind,source_ref),
            ).fetchone() is not None:
                raise ValueError("historical financial source requires review")

            if supersedes_id:
                old = c.execute(
                    """
                    SELECT account_id,currency,status FROM transactions
                    WHERE transaction_id=?
                    """,
                    (supersedes_id,),
                ).fetchone()
                if old is None:
                    raise KeyError(supersedes_id)
                if old["account_id"] != account_id or old["currency"] != currency:
                    raise ValueError(
                        "superseded transaction must belong to the same account and currency"
                    )
                if old["status"] == "superseded":
                    raise ValueError("transaction is already superseded")

            c.execute(
                """
                INSERT INTO transactions(
                    transaction_id,account_id,occurred_at,posted_at,amount_minor,
                    currency,description,merchant_id,category_id,transaction_type,
                    status,source_kind,source_ref,source_sha256,confidence,
                    metadata_json,supersedes_id,created_at,updated_at
                ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                """,
                (
                    transaction_id, account_id, occurred_at,
                    str(posted_at).strip() if posted_at else None,
                    amount_minor, currency, description[:1000], merchant_id,
                    category_id, transaction_type, status, source_kind,
                    source_ref[:1000],
                    str(source_sha256).lower()[:128] if source_sha256 else None,
                    confidence,
                    json.dumps(metadata or {}, sort_keys=True, default=str),
                    supersedes_id, ts, ts,
                ),
            )
            if supersedes_id:
                c.execute(
                    """
                    UPDATE transactions
                    SET status='superseded',updated_at=?
                    WHERE transaction_id=?
                    """,
                    (ts, supersedes_id),
                )
                self._event(
                    c, "TRANSACTION_SUPERSEDED", "transaction", supersedes_id,
                    actor=actor, payload={"replacement_id": transaction_id},
                )
            self._event(
                c, "TRANSACTION_RECORDED", "transaction", transaction_id,
                actor=actor,
                payload={
                    "account_id": account_id,
                    "amount_minor": amount_minor,
                    "currency": currency,
                    "source_kind": source_kind,
                    "source_ref": source_ref,
                    "supersedes_id": supersedes_id,
                },
            )
            row = c.execute(
                "SELECT * FROM transactions WHERE transaction_id=?",
                (transaction_id,),
            ).fetchone()
        item = dict(row)
        item["metadata"] = self._decode(item.pop("metadata_json"))
        item["deduplicated"] = False
        return item

    def add_balance_snapshot(
        self,
        *,
        account_id: str,
        balance_minor: int,
        currency: str,
        observed_at: str,
        source_kind: str,
        source_ref: str,
        available_minor: int | None = None,
        source_sha256: str | None = None,
        metadata: dict[str, Any] | None = None,
        actor: str = "system",
    ) -> dict[str, Any]:
        currency = _currency(currency)
        balance_minor = _minor(balance_minor, "balance_minor")
        available = (
            _minor(available_minor, "available_minor")
            if available_minor is not None
            else None
        )
        observed_at = str(observed_at or "").strip()
        source_kind = str(source_kind or "").strip().lower()
        source_ref = str(source_ref or "").strip()
        if not observed_at or not source_kind or not source_ref:
            raise ValueError("observed_at, source_kind, and source_ref are required")
        if len(source_ref)>1000:
            raise ValueError("financial source reference exceeds storage bound")
        snapshot_id = "fin-bal-" + uuid.uuid4().hex
        ts = now()
        with self.connect() as c:
            c.execute("BEGIN IMMEDIATE")
            account = c.execute(
                "SELECT currency FROM accounts WHERE account_id=?",
                (account_id,),
            ).fetchone()
            if account is None:
                raise KeyError(account_id)
            if account["currency"] != currency:
                raise ValueError("balance currency must match account currency")
            existing = c.execute(
                "SELECT * FROM balance_snapshots WHERE source_kind=? AND source_ref=?",
                (source_kind, source_ref),
            ).fetchone()
            if existing is not None:
                required = {"account_id":account_id,"balance_minor":balance_minor,
                    "currency":currency,"observed_at":observed_at}
                optional = {"available_minor":available,
                    "source_sha256":str(source_sha256).lower()[:128] if source_sha256 else None,
                    "metadata_json":json.dumps(metadata,sort_keys=True,default=str) if metadata is not None else None}
                if (any(existing[key]!=value for key,value in required.items())
                        or any(value is not None and existing[key]!=value for key,value in optional.items())):
                    raise ValueError("financial balance source conflict; review required")
                item = dict(existing)
                item["metadata"] = self._decode(item.pop("metadata_json"))
                item["deduplicated"] = True
                return item
            c.execute(
                """
                INSERT INTO balance_snapshots(
                    snapshot_id,account_id,balance_minor,available_minor,currency,
                    observed_at,source_kind,source_ref,source_sha256,metadata_json,created_at
                ) VALUES(?,?,?,?,?,?,?,?,?,?,?)
                """,
                (
                    snapshot_id, account_id, balance_minor, available, currency,
                    observed_at, source_kind, source_ref[:1000],
                    str(source_sha256).lower()[:128] if source_sha256 else None,
                    json.dumps(metadata or {}, sort_keys=True, default=str),
                    ts,
                ),
            )
            self._event(
                c, "BALANCE_RECORDED", "balance", snapshot_id,
                actor=actor,
                payload={
                    "account_id": account_id,
                    "balance_minor": balance_minor,
                    "currency": currency,
                },
            )
            row = c.execute(
                "SELECT * FROM balance_snapshots WHERE snapshot_id=?",
                (snapshot_id,),
            ).fetchone()
        item = dict(row)
        item["metadata"] = self._decode(item.pop("metadata_json"))
        item["deduplicated"] = False
        return item

    def add_obligation(
        self,
        *,
        person_id: str,
        payee: str,
        obligation_type: str,
        currency: str,
        source_kind: str,
        source_ref: str,
        account_id: str | None = None,
        amount_minor: int | None = None,
        cadence: str | None = None,
        next_due_at: str | None = None,
        metadata: dict[str, Any] | None = None,
        actor: str = "owner",
    ) -> dict[str, Any]:
        person_id = str(person_id or "").strip()
        payee = str(payee or "").strip()
        obligation_type = str(obligation_type or "").strip().lower()
        source_kind = str(source_kind or "").strip().lower()
        source_ref = str(source_ref or "").strip()
        if not person_id or not payee or not source_kind or not source_ref:
            raise ValueError("person_id, payee, source_kind, and source_ref are required")
        if len(source_ref)>1000:
            raise ValueError("financial source reference exceeds storage bound")
        if obligation_type not in OBLIGATION_TYPES:
            raise ValueError("unsupported obligation_type")
        currency = _currency(currency)
        amount = _minor(amount_minor) if amount_minor is not None else None
        obligation_id = "fin-obligation-" + uuid.uuid4().hex
        ts = now()
        with self.connect() as c:
            c.execute("BEGIN IMMEDIATE")
            if account_id:
                account = c.execute(
                    "SELECT person_id,currency FROM accounts WHERE account_id=?",
                    (account_id,),
                ).fetchone()
                if account is None:
                    raise KeyError(account_id)
                if account["person_id"] != person_id:
                    raise ValueError("obligation account belongs to a different person")
                if account["currency"] != currency:
                    raise ValueError("obligation currency must match account currency")
            existing = c.execute(
                "SELECT * FROM obligations WHERE source_kind=? AND source_ref=? LIMIT 2",
                (source_kind,source_ref),
            ).fetchall()
            if len(existing)>1:
                raise ValueError("historical obligation source requires review")
            if existing:
                prior=existing[0]
                required={"person_id":person_id,"account_id":account_id,"payee":payee[:500],
                    "obligation_type":obligation_type,"amount_minor":amount,"currency":currency,
                    "cadence":str(cadence)[:120] if cadence else None,
                    "next_due_at":str(next_due_at) if next_due_at else None,"status":"active"}
                if (any(prior[key]!=value for key,value in required.items()) or
                    (metadata is not None and prior["metadata_json"]!=json.dumps(metadata,sort_keys=True,default=str))):
                    raise ValueError("obligation source conflict; review required")
                item=dict(prior)
                item["metadata"]=self._decode(item.pop("metadata_json"))
                return item
            c.execute(
                """
                INSERT INTO obligations(
                    obligation_id,person_id,account_id,payee,obligation_type,
                    amount_minor,currency,cadence,next_due_at,status,source_kind,
                    source_ref,metadata_json,created_at,updated_at
                ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                """,
                (
                    obligation_id, person_id, account_id, payee[:500],
                    obligation_type, amount, currency,
                    str(cadence)[:120] if cadence else None,
                    str(next_due_at) if next_due_at else None,
                    "active", source_kind, source_ref[:1000],
                    json.dumps(metadata or {}, sort_keys=True, default=str),
                    ts, ts,
                ),
            )
            self._event(
                c, "OBLIGATION_RECORDED", "obligation", obligation_id,
                actor=actor,
                payload={"person_id": person_id, "obligation_type": obligation_type},
            )
            row = c.execute(
                "SELECT * FROM obligations WHERE obligation_id=?",
                (obligation_id,),
            ).fetchone()
        item = dict(row)
        item["metadata"] = self._decode(item.pop("metadata_json"))
        return item

    def preview_statement_reconciliation(self, *, person_id: str, account_id: str,
                                         statement: dict) -> dict[str, Any]:
        """Read-only review of a supplied statement; no ledger updates."""
        clean=clean_statement(statement)
        if not isinstance(person_id,str) or not person_id.strip() or not isinstance(account_id,str) or not account_id.strip():
            raise ValueError("selected account and person required")
        uri=self.db_path.absolute().as_uri()+"?mode=ro"
        with closing(sqlite3.connect(uri,uri=True,timeout=.5)) as c:
            c.row_factory=sqlite3.Row
            c.execute("PRAGMA query_only=ON")
            c.execute("BEGIN")
            account=c.execute("SELECT currency FROM accounts WHERE account_id=? AND person_id=?",
                (account_id,person_id)).fetchone()
            if account is None:
                raise KeyError("financial account unavailable")
            if account["currency"]!=clean["currency"]:
                raise ValueError("statement currency does not match selected account")
            facts=[]
            for item in clean["rows"]:
                # Limit two receipts to distinguish unique vs ambiguous
                # historical rows without collecting extra account contents.
                facts.extend(dict(row) for row in c.execute(
                    "SELECT source_ref,amount_minor,currency,status FROM transactions "
                    "WHERE account_id=? AND source_kind=? AND source_ref=? LIMIT 2",
                    (account_id,clean["source_kind"],item["source_ref"])).fetchall())
            return project_statement(clean,facts)

    def preview_transfer_pair(self, *, person_id: str, debit_transaction_id: str,
                              credit_transaction_id: str, max_days: int = 3) -> dict[str, Any]:
        """Review two explicitly selected existing records, with no ledger writes."""
        if not isinstance(person_id,str) or not person_id.strip():
            raise ValueError("selected person required")
        uri=self.db_path.absolute().as_uri()+"?mode=ro"
        values=[]
        with closing(sqlite3.connect(uri,uri=True,timeout=.5)) as c:
            c.row_factory=sqlite3.Row
            c.execute("PRAGMA query_only=ON")
            c.execute("BEGIN")
            for txn in (debit_transaction_id,credit_transaction_id):
                row=c.execute(
                    "SELECT t.transaction_id,t.account_id,t.amount_minor,t.currency,t.transaction_type,"
                    "t.status,t.occurred_at,t.updated_at FROM transactions t JOIN accounts a ON a.account_id=t.account_id "
                    "WHERE t.transaction_id=? AND a.person_id=?", (txn,person_id)).fetchone()
                if row is None:
                    raise KeyError("selected financial transaction unavailable")
                values.append(dict(row))
        return project_transfer_pair(*values,max_days=max_days)

    def retire_reviewed_obligation(self, *, person_id: str, obligation_id: str,
                                   expected_updated_at: str, review_ref: str,
                                   actor: str = "owner") -> dict[str, Any]:
        """End a selected recorded obligation after explicit local review.

        This only retires a database record; no subscription or payment is
        cancelled with an outside service. Historical facts remain intact.
        """
        for value in (person_id,obligation_id,expected_updated_at,review_ref):
            if type(value) is not str or not value.strip() or len(value)>240:
                raise ValueError("explicit obligation review identity required")
        with self.connect() as c:
            c.execute("BEGIN IMMEDIATE")
            prior=c.execute("SELECT * FROM obligations WHERE obligation_id=? AND person_id=?",
                            (obligation_id,person_id)).fetchone()
            if prior is None:
                raise KeyError("selected obligation unavailable")
            if prior["status"]=="ended":
                receipt=c.execute("SELECT payload_json FROM financial_events WHERE "
                    "entity_type='obligation' AND entity_id=? AND event_type='OBLIGATION_RETIRED' "
                    "ORDER BY seq DESC LIMIT 1",(obligation_id,)).fetchone()
                expected={"person_id":person_id,"previous_updated_at":expected_updated_at,
                          "review_ref":review_ref}
                if receipt is None or self._decode(receipt["payload_json"])!=expected:
                    raise ValueError("existing retirement requires review")
                row=prior
            else:
                if prior["status"] not in {"active","paused"} or prior["updated_at"]!=expected_updated_at:
                    raise ValueError("obligation review is stale or unavailable")
                ts=now()
                result=c.execute("UPDATE obligations SET status='ended',updated_at=? "
                    "WHERE obligation_id=? AND person_id=? AND updated_at=?",
                    (ts,obligation_id,person_id,expected_updated_at))
                if result.rowcount!=1:
                    raise ValueError("obligation review is stale")
                self._event(c,"OBLIGATION_RETIRED","obligation",obligation_id,actor=actor,
                            payload={"person_id":person_id,"previous_updated_at":expected_updated_at,
                                     "review_ref":review_ref})
                row=c.execute("SELECT * FROM obligations WHERE obligation_id=?",(obligation_id,)).fetchone()
        item=dict(row)
        item["metadata"]=self._decode(item.pop("metadata_json"))
        return item

    def revise_reviewed_obligation(self, *, person_id: str, obligation_id: str,
                                   expected_updated_at: str, review_ref: str,
                                   amount_minor: int | None, next_due_at: str,
                                   confirm: bool, actor: str) -> dict[str, Any]:
        """Append a locally reviewed due-date/amount correction; no payment."""
        if confirm is not True:
            raise ValueError("explicit obligation revision confirmation required")
        for value in (person_id,obligation_id,expected_updated_at,review_ref,actor):
            if (type(value) is not str or not value.strip() or value!=value.strip()
                    or len(value)>200 or any(ord(ch)<32 for ch in value)):
                raise ValueError("explicit obligation revision identity required")
        due=forecast_window(next_due_at,next_due_at)[0].isoformat()
        amount=_minor(amount_minor) if amount_minor is not None else None
        if amount is not None and amount<0:
            raise ValueError("recorded obligation amount must be nonnegative")
        # Fixed correction lane, scoped to a prior exact record and review.
        source_kind="owner_obligation_revision"
        source_ref=obligation_id+":"+review_ref
        request={"person_id":person_id,"previous_updated_at":expected_updated_at,
                 "review_ref":review_ref,"amount_minor":amount,"next_due_at":due}
        with self.connect() as c:
            c.execute("BEGIN IMMEDIATE")
            prior=c.execute("SELECT * FROM obligations WHERE obligation_id=? AND person_id=?",
                            (obligation_id,person_id)).fetchone()
            if prior is None:
                raise KeyError("selected obligation unavailable")
            kind,ref=prior["source_kind"],prior["source_ref"]
            if (type(kind) is not str or not kind.strip() or kind!=kind.strip() or
                    type(ref) is not str or not ref.strip() or ref!=ref.strip() or len(ref)>1000 or
                    len(c.execute("SELECT 1 FROM obligations WHERE source_kind=? AND source_ref=? LIMIT 2",
                                  (kind,ref)).fetchall())!=1):
                raise ValueError("selected obligation source requires review")
            if prior["account_id"] is not None:
                account=c.execute("SELECT person_id,currency,status FROM accounts WHERE account_id=?",
                                  (prior["account_id"],)).fetchone()
                if (account is None or account["person_id"]!=person_id or account["currency"]!=prior["currency"]
                        or account["status"]!="active"):
                    raise ValueError("selected obligation account unavailable")
            rows=c.execute("SELECT * FROM obligations WHERE source_kind=? AND source_ref=? LIMIT 2",
                           (source_kind,source_ref)).fetchall()
            unchanged=("person_id","account_id","payee","obligation_type","currency","cadence","metadata_json")
            if prior["status"]=="ended":
                receipts=c.execute("SELECT actor,payload_json FROM financial_events WHERE entity_type='obligation' "
                                   "AND entity_id=? AND event_type='OBLIGATION_REVISED' LIMIT 2",
                                   (obligation_id,)).fetchall()
                if len(rows)!=1 or len(receipts)!=1:
                    raise ValueError("existing obligation revision requires review")
                result=rows[0]
                expected={**request,"replacement_obligation_id":result["obligation_id"]}
                if (receipts[0]["actor"]!=actor or self._decode(receipts[0]["payload_json"])!=expected
                        or result["status"]!="active" or result["amount_minor"]!=amount or result["next_due_at"]!=due
                        or result["created_at"]!=prior["updated_at"] or result["updated_at"]!=result["created_at"]
                        or any(result[key]!=prior[key] for key in unchanged)):
                    raise ValueError("existing obligation revision requires review")
            else:
                if prior["status"]!="active" or prior["updated_at"]!=expected_updated_at or rows:
                    raise ValueError("obligation revision is stale or unavailable")
                if prior["amount_minor"]==amount and prior["next_due_at"]==due:
                    raise ValueError("obligation revision has no changed fact")
                replacement="fin-obligation-"+uuid.uuid4().hex
                ts=now()
                changed=c.execute("UPDATE obligations SET status='ended',updated_at=? "
                                  "WHERE obligation_id=? AND person_id=? AND status='active' AND updated_at=?",
                                  (ts,obligation_id,person_id,expected_updated_at))
                if changed.rowcount!=1:
                    raise ValueError("obligation revision is stale")
                c.execute(
                    "INSERT INTO obligations(obligation_id,person_id,account_id,payee,obligation_type,"
                    "amount_minor,currency,cadence,next_due_at,status,source_kind,source_ref,metadata_json,created_at,updated_at)"
                    "VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                    (replacement,person_id,prior["account_id"],prior["payee"],prior["obligation_type"],
                     amount,prior["currency"],prior["cadence"],due,"active",source_kind,source_ref,prior["metadata_json"],ts,ts))
                self._event(c,"OBLIGATION_REVISED","obligation",obligation_id,actor=actor,
                            payload={**request,"replacement_obligation_id":replacement})
                result=c.execute("SELECT * FROM obligations WHERE obligation_id=?",(replacement,)).fetchone()
        item=dict(result)
        item["metadata"]=self._decode(item.pop("metadata_json"))
        return item

    def preview_category_classification(self, *, person_id, transaction_id,
                                        expected_updated_at, rules):
        """Review-only explicit rule match; existing service authorization required."""
        from services.financial.msc_financial_review_proposals import preview_classification
        return preview_classification(self.db_path,person_id=person_id,transaction_id=transaction_id,
                                      expected_updated_at=expected_updated_at,rules=rules)

    def apply_reviewed_classification(self, *, person_id, transaction_id, expected_updated_at,
                                      rules, expected_review_sha256, confirm, actor):
        """Record only a manually confirmed category correction, not money movement."""
        from services.financial.msc_financial_review_proposals import preview_classification
        if (confirm is not True or type(expected_review_sha256) is not str
                or not re.fullmatch(r"[a-f0-9]{64}",expected_review_sha256)
                or type(actor) is not str or not actor.strip() or len(actor)>200):
            raise ValueError("explicit exact classification review required")
        with self.connect() as c:
            c.execute("BEGIN IMMEDIATE")
            review=preview_classification(self.db_path,person_id=person_id,transaction_id=transaction_id,
                expected_updated_at=expected_updated_at,rules=rules,_connection=c)
            if review["status"]!="review_required" or review["review_sha256"]!=expected_review_sha256:
                raise ValueError("classification review stale or unavailable")
            source_kind="owner_category_correction"
            source_ref=transaction_id+":"+expected_review_sha256
            if c.execute("SELECT 1 FROM transactions WHERE source_kind=? AND source_ref=? LIMIT 1",
                         (source_kind,source_ref)).fetchone() is not None:
                raise ValueError("classification source requires review")
            replacement="fin-txn-"+uuid.uuid4().hex
            ts=now()
            changed=c.execute("UPDATE transactions SET status='superseded',updated_at=? "
                              "WHERE transaction_id=? AND status='posted' AND updated_at=?",
                              (ts,transaction_id,expected_updated_at))
            if changed.rowcount!=1:
                raise ValueError("classification review stale or unavailable")
            c.execute("INSERT INTO transactions(transaction_id,account_id,occurred_at,posted_at,amount_minor,"
                "currency,description,merchant_id,category_id,transaction_type,status,source_kind,source_ref,"
                "source_sha256,confidence,metadata_json,supersedes_id,created_at,updated_at) "
                "SELECT ?, account_id,occurred_at,posted_at,amount_minor,currency,description,merchant_id,?,"
                "transaction_type,'posted',?,?,source_sha256,confidence,metadata_json,transaction_id,?,? "
                "FROM transactions WHERE transaction_id=?",
                (replacement,review["proposed_category_id"],source_kind,source_ref,ts,ts,transaction_id))
            self._event(c,"CATEGORY_CORRECTED","transaction",transaction_id,actor=actor,
                payload={"replacement_transaction_id":replacement,"review_sha256":expected_review_sha256,
                         "category_id":review["proposed_category_id"],"person_id":person_id})
        return {"status":"applied","replacement_transaction_id":replacement,"review_sha256":expected_review_sha256,
                "payment_performed":False,"external_action":False}

    def preview_recurring_proposal(self, *, person_id, obligation_id,
                                   expected_updated_at, dates, currency):
        """Preview explicit date declarations; no inferred occurrences or writes."""
        from services.financial.msc_financial_review_proposals import preview_recurring
        return preview_recurring(self.db_path,person_id=person_id,obligation_id=obligation_id,
                                 expected_updated_at=expected_updated_at,dates=dates,currency=currency)

    def record_reviewed_recurring_proposal(self, *, person_id, obligation_id,
                                           expected_updated_at, dates, currency, proposal_id,
                                           expected_review_sha256, confirm, actor):
        """Record a draft only after explicit exact review; never schedule a payment."""
        from services.financial.msc_financial_review_proposals import preview_recurring
        if (confirm is not True or type(expected_review_sha256) is not str
                or not re.fullmatch(r"[a-f0-9]{64}",expected_review_sha256)):
            raise ValueError("explicit recurring draft review required")
        for value in (proposal_id,actor):
            if (type(value) is not str or not value.strip() or value!=value.strip()
                    or len(value)>200 or any(ord(ch)<32 for ch in value)):
                raise ValueError("explicit recurring draft identity required")
        with self.connect() as c:
            c.execute("BEGIN IMMEDIATE")
            review=preview_recurring(self.db_path,person_id=person_id,obligation_id=obligation_id,
                expected_updated_at=expected_updated_at,dates=dates,currency=currency,_connection=c)
            if review["status"]!="review_required" or review["review_sha256"]!=expected_review_sha256:
                raise ValueError("recurring draft review stale or unavailable")
            facts={"proposal_id":proposal_id,"person_id":person_id,"obligation_id":obligation_id,
                "source_updated_at":expected_updated_at,"review_sha256":expected_review_sha256,
                "dates_json":json.dumps(dates,separators=(",",":")),
                "occurrences_json":json.dumps(review["occurrences"],sort_keys=True,separators=(",",":")),
                "currency":currency,"proposed_total_minor":review["proposed_total_minor"],"status":"draft","actor":actor}
            prior=c.execute("SELECT * FROM recurring_proposals WHERE proposal_id=?",(proposal_id,)).fetchone()
            if prior is not None:
                if any(prior[key]!=value for key,value in facts.items()):
                    raise ValueError("recurring proposal identity conflict; review required")
            else:
                c.execute("INSERT INTO recurring_proposals(proposal_id,person_id,obligation_id,source_updated_at,"
                    "review_sha256,dates_json,occurrences_json,currency,proposed_total_minor,status,actor,created_at) "
                    "VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",(*facts.values(),now()))
                self._event(c,"RECURRING_DRAFT_RECORDED","recurring_proposal",proposal_id,actor=actor,
                            payload={"person_id":person_id,"review_sha256":expected_review_sha256})
            row=c.execute("SELECT * FROM recurring_proposals WHERE proposal_id=? AND person_id=?",
                          (proposal_id,person_id)).fetchone()
            return self._recurring_draft_projection(row,review_current=True)

    @staticmethod
    def _recurring_draft_projection(row, *, review_current):
        pin=row["review_sha256"]; currency=row["currency"]
        valid_pin=type(pin) is str and re.fullmatch(r"[a-f0-9]{64}",pin) is not None
        valid_currency=type(currency) is str and re.fullmatch(r"[A-Z]{3}",currency) is not None
        review_current=review_current and valid_pin and valid_currency
        return {"proposal_id":row["proposal_id"],"status":"draft","review_sha256":pin if valid_pin else None,
                "source_state":"review_current" if review_current else "held_source_changed",
                "currency":currency if valid_currency else None,"proposed_total_minor":row["proposed_total_minor"] if review_current else None,
                "occurrences":json.loads(row["occurrences_json"]) if review_current else [],
                "scheduled":False,"payment_performed":False}

    def read_recurring_proposal(self, *, person_id, proposal_id):
        """Read the exact scoped draft, holding values when its original review is stale."""
        from services.financial.msc_financial_review_proposals import preview_recurring
        for value in (person_id,proposal_id):
            if type(value) is not str or not value.strip() or len(value)>240:
                raise ValueError("explicit recurring draft identity required")
        uri=self.db_path.absolute().as_uri()+"?mode=ro"
        with closing(sqlite3.connect(uri,uri=True,timeout=.5)) as c:
            c.row_factory=sqlite3.Row
            c.execute("PRAGMA query_only=ON")
            c.execute("BEGIN")
            row=c.execute("SELECT * FROM recurring_proposals WHERE person_id=? AND proposal_id=?",
                          (person_id,proposal_id)).fetchone()
            if row is None:
                raise KeyError("selected recurring draft unavailable")
            try:
                if len(row["dates_json"])>4096 or len(row["occurrences_json"])>32768:
                    raise ValueError("invalid recurring draft")
                dates=json.loads(row["dates_json"])
                reviewed=preview_recurring(self.db_path,person_id=person_id,obligation_id=row["obligation_id"],
                    expected_updated_at=row["source_updated_at"],dates=dates,currency=row["currency"],_connection=c)
                current=(reviewed["status"]=="review_required" and reviewed["review_sha256"]==row["review_sha256"]
                         and reviewed["proposed_total_minor"]==row["proposed_total_minor"]
                         and reviewed["occurrences"]==json.loads(row["occurrences_json"]))
            except (ValueError,TypeError,RecursionError):
                current=False
            return self._recurring_draft_projection(row,review_current=current)

    def record_budget_proposal(self, *, person_id: str, proposal_id: str,
                               currency: str, period: str, amount_minor: int,
                               source_ref: str, category_id: str | None = None,
                               actor: str = "owner") -> dict[str, Any]:
        """Record a manual budget proposal, not a balance or spending authorization."""
        if type(period) is not str or not re.fullmatch(r"[0-9]{4}-[0-9]{2}", period):
            raise ValueError("budget period must be YYYY-MM")
        datetime.date.fromisoformat(period+"-01")
        amount = _minor(amount_minor)
        if amount < 0:
            raise ValueError("budget proposal must be nonnegative")
        fields={"period":period,"amount_minor":amount,"category_id":category_id}
        return self._record_planning_proposal("budgets",person_id,proposal_id,currency,
                                             source_ref,fields,actor)

    def record_goal_proposal(self, *, person_id: str, proposal_id: str,
                             currency: str, title: str, target_minor: int,
                             source_ref: str, target_at: str | None = None,
                             actor: str = "owner") -> dict[str, Any]:
        """Record a manual goal proposal; no funds are reserved or moved."""
        if type(title) is not str or not title.strip() or len(title)>240:
            raise ValueError("bounded goal title required")
        if target_at is not None:
            forecast_window(target_at,target_at)
        amount=_minor(target_minor)
        if amount < 0:
            raise ValueError("goal proposal must be nonnegative")
        fields={"title":title.strip(),"target_minor":amount,"target_at":target_at}
        return self._record_planning_proposal("goals",person_id,proposal_id,currency,
                                             source_ref,fields,actor)

    def _record_planning_proposal(self, table, person_id, proposal_id, currency,
                                  source_ref, fields, actor):
        # The two callers select fixed table/field names; nothing is caller-supplied SQL.
        if table not in {"budgets","goals"}:
            raise ValueError("unsupported proposal type")
        for value in (person_id,proposal_id,source_ref):
            if type(value) is not str or not value.strip() or len(value)>240:
                raise ValueError("bounded explicit proposal identity and provenance required")
        currency=_currency(currency)
        id_column="budget_id" if table=="budgets" else "goal_id"
        metadata=json.dumps({"source_kind":"manual_proposal","source_ref":source_ref},sort_keys=True)
        facts={id_column:proposal_id,"person_id":person_id,"currency":currency,
               "status":"draft","metadata_json":metadata,**fields}
        with self.connect() as c:
            c.execute("BEGIN IMMEDIATE")
            if table=="budgets" and fields["category_id"] is not None:
                category=c.execute("SELECT status FROM categories WHERE category_id=?",
                                   (fields["category_id"],)).fetchone()
                if category is None or category["status"]!="active":
                    raise ValueError("active category required")
            prior=c.execute(f"SELECT * FROM {table} WHERE {id_column}=?",(proposal_id,)).fetchone()
            if prior is not None:
                if any(prior[k]!=v for k,v in facts.items()):
                    raise ValueError("proposal identity conflict; review required")
                row=prior
            else:
                ts=now()
                values={**facts,"created_at":ts,"updated_at":ts}
                columns=",".join(values)
                params=",".join("?" for _ in values)
                c.execute(f"INSERT INTO {table} ({columns}) VALUES ({params})",tuple(values.values()))
                entity="budget" if table=="budgets" else "goal"
                self._event(c,"PLANNING_PROPOSAL_RECORDED",entity,proposal_id,actor=actor,
                            payload={"person_id":person_id,"source_kind":"manual_proposal"})
                row=c.execute(f"SELECT * FROM {table} WHERE {id_column}=?",(proposal_id,)).fetchone()
        item=dict(row)
        item["metadata"]=self._decode(item.pop("metadata_json"))
        return item

    def preview_recorded_due_dates(self, *, person_id: str, currency: str,
                                   start: str, end: str) -> dict[str, Any]:
        """Scoped, bounded observation of recorded next-due dates; not a payment forecast."""
        if type(person_id) is not str or not person_id.strip():
            raise ValueError("selected person required")
        currency = _currency(currency)
        forecast_window(start,end)
        uri=self.db_path.absolute().as_uri()+"?mode=ro"
        with closing(sqlite3.connect(uri,uri=True,timeout=.5)) as c:
            c.row_factory=sqlite3.Row
            c.execute("PRAGMA query_only=ON")
            rows=c.execute(
                "SELECT obligation_id,obligation_type,amount_minor,next_due_at,"
                "source_kind,source_ref,cadence FROM obligations "
                "WHERE person_id=? AND currency=? AND status='active' "
                "ORDER BY obligation_id LIMIT ?",(person_id,currency,MAX_ROWS+1)).fetchall()
        return project_due_dates(rows,start=start,end=end,currency=currency)

    def review_transaction_page(self, *, person_id: str, currency: str,
                                status: str = "posted", limit: int = 25,
                                offset: int = 0, snapshot: str | None = None):
        """Read a fixed bounded scope; no implicit consent or route authorization."""
        from services.storage.msc_review_page import validate_page, project_page, MAX_REVIEW_ROWS
        validate_page(person_id,limit,offset,snapshot)
        currency=_currency(currency)
        if type(status) is not str or status not in TRANSACTION_STATUSES:
            raise ValueError("unsupported_transaction_status")
        from services.financial.msc_financial_balance_review import EXPLICIT_INSTANT
        def held(reason):
            return {"status":"held","reason":reason,"items":[],"total":None,
                    "snapshot":None,"next_offset":None,"read_only":True}
        uri=self.db_path.absolute().as_uri()+"?mode=ro"
        try:
            with closing(sqlite3.connect(uri,uri=True,timeout=.5)) as c:
                c.row_factory=sqlite3.Row
                c.execute("PRAGMA query_only=ON")
                rows=c.execute(
                    "SELECT t.transaction_id,t.occurred_at,t.amount_minor,t.currency,t.transaction_type,"
                    "t.status,t.updated_at,a.currency AS account_currency "
                    "FROM transactions t JOIN accounts a ON a.account_id=t.account_id "
                    "WHERE a.person_id=? AND t.currency=? AND t.status=? "
                    "ORDER BY t.occurred_at,t.transaction_id LIMIT ?",
                    (person_id,currency,status,MAX_REVIEW_ROWS+1)).fetchall()
        except sqlite3.Error:
            return held("review_source_unavailable")
        if len(rows)>MAX_REVIEW_ROWS:
            return held("review_row_limit_exceeded")
        projected=[]
        for row in rows:
            item=dict(row)
            stamp=item["occurred_at"]
            if (type(item["amount_minor"]) is not int
                    or item.pop("account_currency")!=currency
                    or item["transaction_type"] not in TRANSACTION_TYPES
                    or type(stamp) is not str):
                return held("review_record_invalid")
            # A recorded date is valid as a date; an instant must have an
            # explicit offset. Do not infer or echo unrecognized legacy text.
            try:
                if re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}",stamp):
                    datetime.date.fromisoformat(stamp)
                elif EXPLICIT_INSTANT.fullmatch(stamp):
                    datetime.datetime.fromisoformat(stamp.replace("Z","+00:00"))
                else:
                    raise ValueError("unknown recorded time")
            except (ValueError,OverflowError):
                return held("review_record_invalid")
            # Decimal strings remain exact in web/native clients.
            item["amount_minor"]=str(item["amount_minor"])
            projected.append(item)
        return project_page(projected,scope=["financial",person_id,currency,status],
                            limit=limit,offset=offset,snapshot=snapshot)

    def list_transactions(
        self,
        *,
        person_id: str | None = None,
        account_id: str | None = None,
        limit: int = 200,
    ) -> list[dict[str, Any]]:
        limit = max(1, min(int(limit), 2000))
        sql = """
            SELECT t.*,a.person_id,a.name AS account_name
            FROM transactions t
            JOIN accounts a ON a.account_id=t.account_id
            WHERE t.status!='superseded'
        """
        args: list[Any] = []
        if person_id:
            sql += " AND a.person_id=?"
            args.append(str(person_id))
        if account_id:
            sql += " AND t.account_id=?"
            args.append(str(account_id))
        sql += " ORDER BY t.occurred_at DESC,t.transaction_id DESC LIMIT ?"
        args.append(limit)
        with self.connect() as c:
            rows = c.execute(sql, tuple(args)).fetchall()
        items = []
        for row in rows:
            item = dict(row)
            item["metadata"] = self._decode(item.pop("metadata_json"))
            items.append(item)
        return items

    def register_ingest_candidate(
        self,
        *,
        artifact_id: str,
        job_id: str | None,
        source_name: str | None,
        source_project: str | None,
        relative_path: str,
        artifact_sha256: str,
        person_id: str | None,
        confidence: float,
        payload: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        return register_native_ingest_candidate(
            self.connect,
            prefix="fin-ingest",
            artifact_id=artifact_id,
            job_id=job_id,
            source_name=source_name,
            source_project=source_project,
            relative_path=relative_path,
            artifact_sha256=artifact_sha256,
            person_id=person_id,
            confidence=confidence,
            payload=payload,
        )

    def review_ingest_candidate(
        self,
        candidate_id: str,
        action: str,
        *,
        reviewer: str,
        note: str = "",
    ) -> dict[str, Any]:
        return review_native_ingest_candidate(
            self.connect,
            candidate_id,
            action,
            reviewer=reviewer,
            note=note,
        )

    def retire_ingest_candidate(
        self,
        artifact_id: str,
        source_state: str,
        *,
        reviewer: str = "ingest",
        note: str = "",
    ) -> dict[str, Any] | None:
        return retire_native_ingest_candidate(
            self.connect,
            artifact_id,
            source_state,
            reviewer=reviewer,
            note=note,
        )

    def set_ingest_candidate_status(
        self,
        artifact_id: str,
        status: str,
        *,
        reviewer: str = "ingest",
        note: str = "",
    ) -> dict[str, Any] | None:
        return set_native_ingest_candidate_status(
            self.connect,
            artifact_id,
            status,
            reviewer=reviewer,
            note=note,
        )

    def state(self, *, person_id: str | None = None, limit: int = 100) -> dict[str, Any]:
        limit = max(1, min(int(limit), 500))
        with self.connect() as c:
            c.execute("BEGIN")
            where = ""
            args: list[Any] = []
            if person_id:
                where = " WHERE person_id=?"
                args.append(str(person_id))
            accounts = []
            for row in c.execute(
                "SELECT * FROM accounts" + where + " ORDER BY name LIMIT ?",
                (*args, limit),
            ).fetchall():
                item = dict(row)
                item["metadata"] = self._decode(item.pop("metadata_json"))
                observations = c.execute(
                    "SELECT snapshot_id,observed_at,balance_minor,available_minor,currency,source_kind,source_ref "
                    "FROM balance_snapshots WHERE account_id=? LIMIT ?",
                    (item["account_id"],MAX_BALANCE_OBSERVATIONS+1),
                ).fetchall()
                status, selected_id = select_observation(observations, item["currency"])
                item["latest_balance"] = None
                item["latest_balance_status"] = status
                if selected_id is not None:
                    balance = c.execute(
                        "SELECT * FROM balance_snapshots WHERE account_id=? AND snapshot_id=?",
                        (item["account_id"], selected_id),
                    ).fetchone()
                    if balance is None:
                        item["latest_balance_status"] = "held_invalid_observation"
                    else:
                        item["latest_balance"] = dict(balance)
                        item["latest_balance"]["metadata"] = self._decode(item["latest_balance"].pop("metadata_json"))
                accounts.append(item)

            account_ids = [item["account_id"] for item in accounts]
            tx_count = 0
            if person_id:
                tx_count = int(c.execute(
                    """
                    SELECT COUNT(*) FROM transactions t
                    JOIN accounts a ON a.account_id=t.account_id
                    WHERE a.person_id=? AND t.status!='superseded'
                    """,
                    (person_id,),
                ).fetchone()[0])
            else:
                tx_count = int(c.execute(
                    "SELECT COUNT(*) FROM transactions WHERE status!='superseded'"
                ).fetchone()[0])
            obligation_rows = c.execute(
                """
                SELECT * FROM obligations
                WHERE status='active'
                """ + (" AND person_id=?" if person_id else "")
                + " ORDER BY COALESCE(next_due_at,''),payee LIMIT ?",
                ((person_id, limit) if person_id else (limit,)),
            ).fetchall()
            obligation_items = []
            for row in obligation_rows:
                item = dict(row)
                item["metadata"] = self._decode(item.pop("metadata_json"))
                obligation_items.append(item)
            obligations = len(obligation_items)

            institutions = []
            for row in c.execute(
                "SELECT * FROM institutions WHERE status='active' ORDER BY name LIMIT ?",
                (limit,),
            ).fetchall():
                item = dict(row)
                item["metadata"] = self._decode(item.pop("metadata_json"))
                institutions.append(item)

            categories = []
            for row in c.execute(
                "SELECT * FROM categories WHERE status='active' ORDER BY name LIMIT ?",
                (limit,),
            ).fetchall():
                item = dict(row)
                item["metadata"] = self._decode(item.pop("metadata_json"))
                categories.append(item)

            events = [
                dict(row)
                for row in c.execute(
                    "SELECT * FROM financial_events ORDER BY seq DESC LIMIT ?",
                    (limit,),
                ).fetchall()
            ]
            for event in events:
                event["payload"] = self._decode(event.pop("payload_json"))
        return {
            "ok": True,
            "schema": SCHEMA,
            "person_id": person_id,
            "summary": {
                "accounts": len(accounts),
                "transactions": tx_count,
                "active_obligations": obligations,
                "pending_ingest_candidates": ingest_candidate_counts(
                    self.connect
                )["pending"],
            },
            "institutions": institutions,
            "accounts": accounts,
            "transactions": self.list_transactions(
                person_id=person_id,
                limit=limit,
            ),
            "obligations": obligation_items,
            "categories": categories,
            "events": events,
            "ingest_candidates": list_ingest_candidates(
                self.connect,
                status="pending",
                limit=limit,
            ),
            "policy": {
                "money_storage": "integer_minor_units",
                "provenance_required": True,
                "transaction_corrections": "supersession",
                "silent_overwrite": False,
                "automatic_bank_actions": False,
                "automatic_payment_actions": False,
                "ingest_candidates_owner_review_required": True,
                "ingest_candidate_approval_creates_financial_fact": False,
            },
        }
