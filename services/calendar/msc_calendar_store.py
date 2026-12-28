"""Provenance-first Calendar Node store for MSC.

Imported/extracted dates enter calendar_candidates first. Durable calendar
events are created only by explicit owner confirmation or an explicitly
authorized direct source. Corrections supersede prior rows instead of erasing
history.
"""
from __future__ import annotations

import datetime
import hashlib
import re
import shutil
import stat
from contextlib import closing, contextmanager, nullcontext
import threading
from time import monotonic
import sqlite3
import json
import uuid
from pathlib import Path
from typing import Any

from services.storage.msc_sqlite import durable_connect
from services.calendar.msc_calendar_queue_baseline import queue_baseline
from services.calendar.msc_calendar_temporal import calendar_zone, validate_interval
from services.calendar.msc_calendar_recurrence import preview_recurrence
from services.calendar.msc_calendar_availability import MAX_EVENTS, preview_window
from services.storage.msc_ingest_candidates import (
    ensure_ingest_candidate_schema,
    ingest_candidate_counts,
    list_ingest_candidates,
    register_ingest_candidate as register_native_ingest_candidate,
    retire_ingest_candidate as retire_native_ingest_candidate,
    review_ingest_candidate as review_native_ingest_candidate,
    set_ingest_candidate_status as set_native_ingest_candidate_status,
)


SCHEMA = "MSC-CALENDAR-NODE-1.0"
MANAGED_CONNECTION_LIMIT = 8
MANAGED_CONNECTION_WAIT_SECONDS = 0.5
BATCH_MAX_RECORDS = 8
BATCH_MAX_SECONDS = 4.0
BATCH_UNIT_SECONDS = 0.75
BATCH_BUSY_TIMEOUT_MS = 250
# Conservative engineering reserve for new bounded plain-event units only.
BATCH_DISK_RESERVE_BYTES = 32 * 1024 * 1024
BATCH_MIN_WRITE_ESTIMATE = 4 * 1024 * 1024
BATCH_FIXED_WRITE_OVERHEAD = 1024 * 1024
AUDIT_GENESIS = "0" * 64
AUDIT_REVIEW_LIMIT = 10000
AUDIT_SHA = re.compile(r"[0-9a-f]{64}\Z")
EVENT_KINDS = {
    "event", "appointment", "meeting", "task", "deadline",
    "availability", "travel", "commitment",
}
EVENT_STATUSES = {"tentative", "confirmed", "completed", "cancelled", "superseded"}
CANDIDATE_STATUSES = {"pending", "approved", "rejected", "outdated"}
PARTICIPANT_ROLES = {"organizer", "participant", "attendee", "subject", "related"}
RESPONSE_STATUSES = {"unknown", "needs_action", "accepted", "declined", "tentative"}
REMINDER_METHODS = {"notification", "email", "none"}



def calendar_capability_inventory() -> dict[str, Any]:
    """Describe the actual Calendar Node operations, never grant authority.

    Local write operations are explicit requests to the existing owner/review
    boundary. The store has no external calendar sync or delivery integration.
    """
    reads = ("view_calendar_state", "view_person_timeline")
    writes = ("create_calendar", "create_event", "register_candidate",
              "review_candidate", "review_ingest_candidate",
              "record_reminder", "record_dependency")
    unavailable = ("external_calendar_sync", "send_invitations",
                   "deliver_external_reminders")
    return {
        "schema": "MSC-CALENDAR-CAPABILITIES-1.0",
        "operations": [
            *({"id": key, "status": "implemented", "authority": "existing_read_boundary"}
              for key in reads),
            *({"id": key, "status": "implemented", "authority": "existing_owner_review_boundary"}
              for key in writes),
            *({"id": key, "status": "unavailable", "authority": "none"}
              for key in unavailable),
        ],
        "grant_verified": False,
        "automatic_external_actions": False,
    }


def now() -> str:
    return datetime.datetime.now(datetime.timezone.utc).isoformat()


class BatchCapacityHeld(ValueError):
    def __init__(self, report):
        super().__init__(report["reason"])
        self.report = report


class BatchProjectionHeld(ValueError):
    """A plain-event transaction did not establish its requested postcondition."""


def _batch_projection_matches(event, expected):
    return (type(event) is dict
            and all(event.get(key) == value for key, value in expected.items())
            and event.get("event_kind") == "event" and event.get("status") == "confirmed"
            and event.get("description") == "" and event.get("end_at") is None
            and event.get("all_day") == 0 and event.get("location") is None
            and event.get("recurrence_rule") is None and event.get("supersedes_id") is None
            and event.get("source_sha256") is None and event.get("confidence") == 1.0
            and event.get("metadata_json") == "{}"
            and type(event.get("event_id")) is str and type(event.get("deduplicated")) is bool)


class CalendarStore:
    def __init__(self, db_path: Path | str):
        self._connection_slots = threading.BoundedSemaphore(MANAGED_CONNECTION_LIMIT)
        self._connection_lock = threading.Lock()
        self._connections_active = 0
        self._connections_peak = 0
        self._connection_denials = 0
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init()
        ensure_ingest_candidate_schema(self._managed_connect)

    def connect(self):
        return durable_connect(self.db_path)

    @contextmanager
    def _managed_connect(self, *, deadline=None, audit_read=False):
        """Bound CalendarStore-owned connections and close on every exit.

        Only the bounded local batch path supplies a monotonic deadline.
        SQLite progress and busy limits are cooperative, not an OS I/O timer.
        """
        wait = MANAGED_CONNECTION_WAIT_SECONDS if deadline is None else max(
            0, min(MANAGED_CONNECTION_WAIT_SECONDS, deadline - monotonic()))
        if not self._connection_slots.acquire(timeout=wait):
            with self._connection_lock:
                self._connection_denials += 1
            raise sqlite3.OperationalError("calendar_connection_capacity_unavailable")
        with self._connection_lock:
            self._connections_active += 1
            self._connections_peak = max(self._connections_peak, self._connections_active)
        try:
            if audit_read:
                if deadline is not None:
                    raise ValueError("invalid_calendar_audit_connection")
                # Fixed owned store only; no writable durable-connect policy,
                # schema setup, journal-mode mutation or creation on missing path.
                uri = self.db_path.absolute().as_uri() + "?mode=ro"
                with closing(sqlite3.connect(uri, uri=True, timeout=.5)) as con, con:
                    con.row_factory = sqlite3.Row
                    con.execute("PRAGMA query_only=ON")
                    yield con
            elif deadline is None:
                with closing(self.connect()) as con, con:
                    yield con
            else:
                remaining = deadline - monotonic()
                if remaining <= 0:
                    raise sqlite3.OperationalError("calendar_batch_unit_deadline")
                busy = min(BATCH_BUSY_TIMEOUT_MS, max(1, int(remaining * 1000)))
                with closing(durable_connect(self.db_path, timeout=busy / 1000,
                                             busy_timeout_ms=busy)) as con, con:
                    con.set_progress_handler(lambda: int(monotonic() >= deadline), 1000)
                    try:
                        if monotonic() >= deadline:
                            raise sqlite3.OperationalError("calendar_batch_unit_deadline")
                        yield con
                    finally:
                        # Disable the cooperative interruption before rollback.
                        con.set_progress_handler(None, 0)
                    if monotonic() >= deadline:
                        raise sqlite3.OperationalError("calendar_batch_unit_deadline")
        finally:
            with self._connection_lock:
                self._connections_active -= 1
            self._connection_slots.release()

    def connection_diagnostics(self) -> dict[str, Any]:
        with self._connection_lock:
            return {"scope": "calendar_instance_managed_connections",
                    "limit": MANAGED_CONNECTION_LIMIT, "active": self._connections_active,
                    "peak": self._connections_peak, "capacity_denials": self._connection_denials,
                    "wait_limit_ms": int(MANAGED_CONNECTION_WAIT_SECONDS * 1000),
                    "global_pool_measured": False}

    def _init(self) -> None:
        with self._managed_connect() as c:
            c.executescript(
                """
                CREATE TABLE IF NOT EXISTS calendars (
                    calendar_id TEXT PRIMARY KEY,
                    person_id TEXT NOT NULL,
                    name TEXT NOT NULL,
                    timezone TEXT NOT NULL,
                    status TEXT NOT NULL,
                    metadata_json TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_calendar_person
                    ON calendars(person_id,status,name);

                CREATE TABLE IF NOT EXISTS events (
                    event_id TEXT PRIMARY KEY,
                    calendar_id TEXT NOT NULL,
                    person_id TEXT NOT NULL,
                    event_kind TEXT NOT NULL,
                    title TEXT NOT NULL,
                    description TEXT NOT NULL,
                    start_at TEXT NOT NULL,
                    end_at TEXT,
                    all_day INTEGER NOT NULL,
                    timezone TEXT NOT NULL,
                    location TEXT,
                    recurrence_rule TEXT,
                    status TEXT NOT NULL,
                    source_kind TEXT NOT NULL,
                    source_ref TEXT NOT NULL,
                    source_sha256 TEXT,
                    confidence REAL NOT NULL,
                    metadata_json TEXT NOT NULL,
                    supersedes_id TEXT,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    FOREIGN KEY(calendar_id) REFERENCES calendars(calendar_id),
                    FOREIGN KEY(supersedes_id) REFERENCES events(event_id)
                );
                CREATE UNIQUE INDEX IF NOT EXISTS idx_calendar_event_source
                    ON events(source_kind,source_ref)
                    WHERE status!='superseded';
                CREATE INDEX IF NOT EXISTS idx_calendar_event_time
                    ON events(person_id,start_at,status);
                -- The selected timeline orders active rows by start_at and
                -- event_id, including equal timestamps. Keep the existing
                -- general-purpose index for other query shapes.
                CREATE INDEX IF NOT EXISTS idx_calendar_active_timeline
                    ON events(person_id,start_at,event_id)
                    WHERE status!='superseded';

                CREATE TABLE IF NOT EXISTS event_participants (
                    event_id TEXT NOT NULL,
                    participant_key TEXT NOT NULL,
                    person_id TEXT,
                    display_name TEXT,
                    role TEXT NOT NULL,
                    response_status TEXT NOT NULL,
                    source TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    PRIMARY KEY(event_id,participant_key,role),
                    FOREIGN KEY(event_id) REFERENCES events(event_id) ON DELETE CASCADE
                );

                CREATE TABLE IF NOT EXISTS event_reminders (
                    reminder_id TEXT PRIMARY KEY,
                    event_id TEXT NOT NULL,
                    minutes_before INTEGER NOT NULL,
                    method TEXT NOT NULL,
                    status TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    FOREIGN KEY(event_id) REFERENCES events(event_id) ON DELETE CASCADE
                );

                CREATE TABLE IF NOT EXISTS event_dependencies (
                    event_id TEXT NOT NULL,
                    depends_on_event_id TEXT NOT NULL,
                    relation TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    PRIMARY KEY(event_id,depends_on_event_id,relation),
                    FOREIGN KEY(event_id) REFERENCES events(event_id) ON DELETE CASCADE,
                    FOREIGN KEY(depends_on_event_id) REFERENCES events(event_id) ON DELETE CASCADE
                );

                CREATE TABLE IF NOT EXISTS calendar_candidates (
                    candidate_id TEXT PRIMARY KEY,
                    person_id TEXT,
                    event_kind TEXT NOT NULL,
                    title TEXT NOT NULL,
                    start_at TEXT NOT NULL,
                    end_at TEXT,
                    all_day INTEGER NOT NULL,
                    timezone TEXT NOT NULL,
                    location TEXT,
                    recurrence_rule TEXT,
                    confidence REAL NOT NULL,
                    source_kind TEXT NOT NULL,
                    source_ref TEXT NOT NULL,
                    source_sha256 TEXT,
                    payload_json TEXT NOT NULL,
                    status TEXT NOT NULL,
                    reviewed_by TEXT,
                    review_note TEXT,
                    resulting_event_id TEXT,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    FOREIGN KEY(resulting_event_id) REFERENCES events(event_id)
                );
                CREATE UNIQUE INDEX IF NOT EXISTS idx_calendar_candidate_source
                    ON calendar_candidates(source_kind,source_ref);
                CREATE INDEX IF NOT EXISTS idx_calendar_candidate_review
                    ON calendar_candidates(status,created_at DESC);

                CREATE TABLE IF NOT EXISTS calendar_candidate_reviews (
                    review_id TEXT PRIMARY KEY,
                    candidate_id TEXT NOT NULL,
                    action TEXT NOT NULL,
                    reviewer TEXT NOT NULL,
                    note TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    FOREIGN KEY(candidate_id) REFERENCES calendar_candidates(candidate_id) ON DELETE CASCADE
                );

                CREATE TABLE IF NOT EXISTS calendar_events_audit (
                    seq INTEGER PRIMARY KEY AUTOINCREMENT,
                    audit_id TEXT NOT NULL UNIQUE,
                    event_type TEXT NOT NULL,
                    entity_type TEXT NOT NULL,
                    entity_id TEXT NOT NULL,
                    actor TEXT NOT NULL,
                    payload_json TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_calendar_audit_entity
                    ON calendar_events_audit(entity_type,entity_id,seq DESC);
                CREATE TABLE IF NOT EXISTS calendar_audit_receipts (
                    seq INTEGER PRIMARY KEY,
                    previous_sha256 TEXT NOT NULL,
                    receipt_sha256 TEXT NOT NULL,
                    FOREIGN KEY(seq) REFERENCES calendar_events_audit(seq) ON DELETE RESTRICT
                );
                CREATE TABLE IF NOT EXISTS calendar_audit_chain_checkpoint (
                    singleton INTEGER PRIMARY KEY CHECK(singleton=1),
                    first_seq INTEGER NOT NULL,
                    last_seq INTEGER NOT NULL,
                    head_sha256 TEXT NOT NULL
                );
                """
            )

    @staticmethod
    def _decode(raw: str) -> Any:
        try:
            return json.loads(raw)
        except Exception:
            return {}

    def _audit(
        self,
        c,
        event_type: str,
        entity_type: str,
        entity_id: str,
        *,
        actor: str,
        payload: dict[str, Any] | None = None,
    ) -> None:
        cursor = c.execute(
            """
            INSERT INTO calendar_events_audit(
                audit_id,event_type,entity_type,entity_id,actor,payload_json,created_at
            ) VALUES(?,?,?,?,?,?,?)
            """,
            (
                "cal-audit-" + uuid.uuid4().hex,
                event_type,
                entity_type,
                entity_id,
                str(actor or "system")[:200],
                json.dumps(payload or {}, sort_keys=True, default=str),
                now(),
            ),
        )
        seq = cursor.lastrowid
        row = c.execute("SELECT * FROM calendar_events_audit WHERE seq=?", (seq,)).fetchone()
        previous = c.execute(
            "SELECT seq,receipt_sha256 FROM calendar_audit_receipts ORDER BY seq DESC LIMIT 1"
        ).fetchone()
        # Historical rows are never retroactively represented as verified.
        # When a chain exists, a missing preceding receipt is a held write.
        checkpoint=c.execute("SELECT * FROM calendar_audit_chain_checkpoint WHERE singleton=1").fetchone()
        if ((previous is None) != (checkpoint is None) or
                (previous is not None and (previous["seq"] != seq-1 or
                 not AUDIT_SHA.fullmatch(previous["receipt_sha256"]) or
                 checkpoint["last_seq"]!=previous["seq"] or
                 checkpoint["head_sha256"]!=previous["receipt_sha256"]))):
            raise ValueError("calendar_audit_receipt_discontinuity")
        prior = previous["receipt_sha256"] if previous is not None else AUDIT_GENESIS
        digest=self._audit_digest(row,prior)
        c.execute("INSERT INTO calendar_audit_receipts VALUES(?,?,?)",(seq,prior,digest))
        if checkpoint is None:
            c.execute("INSERT INTO calendar_audit_chain_checkpoint VALUES(1,?,?,?)",(seq,seq,digest))
        else:
            c.execute("UPDATE calendar_audit_chain_checkpoint SET last_seq=?,head_sha256=? WHERE singleton=1",
                      (seq,digest))

    @staticmethod
    def _audit_digest(row, prior):
        fields=("seq","audit_id","event_type","entity_type","entity_id","actor","payload_json","created_at")
        raw=json.dumps({"previous_sha256":prior,"row":{key:row[key] for key in fields}},
                       sort_keys=True,separators=(",",":"),ensure_ascii=True,allow_nan=False).encode("ascii")
        return hashlib.sha256(raw).hexdigest()

    @staticmethod
    def _audit_review_result(*, checked_receipts=None, reason=None):
        return {"schema":"MSC-CALENDAR-AUDIT-REVIEW-1.0","status":"held","reason":reason,
                "checked_receipts":checked_receipts,"historical_unbound_rows":None,"head_sha256":None,
                "independent_head_matched":False,"historical_authenticity_verified":False,
                "read_only":True,"grants_authority":False}

    def _audit_review(self, c, expected_head=None):
        """Bounded receipt consistency, not historical authenticity or a grant."""
        result=self._audit_review_result(checked_receipts=0)
        if expected_head is not None and (type(expected_head) is not str or not AUDIT_SHA.fullmatch(expected_head)):
            result["reason"]="invalid_expected_head"
            return result
        # No writes or historical backfill. A bounded review holds if the
        # audit inventory exceeds the supported local evidence budget.
        if c.execute("SELECT COUNT(*) FROM calendar_events_audit").fetchone()[0]>AUDIT_REVIEW_LIMIT:
            result["reason"]="audit_review_budget_exceeded"
            return result
        rows=c.execute("""
            SELECT a.*,r.previous_sha256,r.receipt_sha256
            FROM calendar_events_audit a
            LEFT JOIN calendar_audit_receipts r ON r.seq=a.seq
            ORDER BY a.seq LIMIT ?
        """,(AUDIT_REVIEW_LIMIT,))
        if c.execute("""SELECT 1 FROM calendar_audit_receipts r
                         LEFT JOIN calendar_events_audit a ON a.seq=r.seq
                         WHERE a.seq IS NULL LIMIT 1""").fetchone() is not None:
            result["reason"]="orphaned_audit_receipt"
            return result
        checkpoint=c.execute("SELECT * FROM calendar_audit_chain_checkpoint WHERE singleton=1").fetchone()
        previous=AUDIT_GENESIS
        bound=False
        old=0
        first_seq=None
        previous_seq=None
        for row in rows:
            if row["receipt_sha256"] is None:
                if bound:
                    result["reason"]="missing_audit_receipt"
                    return result
                old+=1
                continue
            if (row["previous_sha256"]!=previous or
                    row["receipt_sha256"]!=self._audit_digest(row,previous) or
                    (previous_seq is not None and row["seq"]!=previous_seq+1)):
                result["reason"]="audit_receipt_mismatch"
                return result
            if not bound:
                first_seq=row["seq"]
            bound=True
            previous_seq=row["seq"]
            previous=row["receipt_sha256"]
            result["checked_receipts"]+=1
        result["historical_unbound_rows"]=old
        result["head_sha256"]=previous if bound else None
        if ((checkpoint is None) != (not bound) or
                (bound and (checkpoint["first_seq"]!=first_seq or
                checkpoint["last_seq"]!=previous_seq or checkpoint["head_sha256"]!=previous))):
            result["reason"]="audit_checkpoint_mismatch"
            return result
        if expected_head is not None and result["head_sha256"]!=expected_head:
            result["reason"]="independent_head_mismatch"
            return result
        result["independent_head_matched"]=expected_head is not None and bound
        result["status"]="consistent_receipts" if bound else "no_bound_receipts"
        result["reason"]="historical_rows_unbound" if old else None
        return result

    def audit_integrity(self, expected_head=None):
        if expected_head is not None and (type(expected_head) is not str or not AUDIT_SHA.fullmatch(expected_head)):
            return self._audit_review_result(reason="invalid_expected_head")
        try:
            with self._managed_connect(audit_read=True) as c:
                c.execute("BEGIN")
                return self._audit_review(c,expected_head)
        except (OSError, sqlite3.Error):
            # Missing, locked or unreadable store is not an empty audit.
            return self._audit_review_result(reason="audit_review_unavailable")

    @staticmethod
    def _event_fields(
        *,
        event_kind: str,
        title: str,
        start_at: str,
        end_at: str | None,
        all_day: bool,
        timezone: str,
        confidence: float,
    ) -> tuple[str, str, str, str | None, int, str, float]:
        if type(start_at) is not str or (end_at is not None and type(end_at) is not str) or not (type(all_day) is bool or type(all_day) is int and all_day in (0,1)):
            raise ValueError("invalid calendar interval metadata")
        kind = str(event_kind or "").strip().lower()
        title = str(title or "").strip()
        start_at = start_at.strip()
        end = str(end_at).strip() if end_at else None
        timezone = str(timezone or "").strip()
        confidence = float(confidence)
        if kind not in EVENT_KINDS:
            raise ValueError("unsupported event_kind")
        if not title or not start_at or not timezone:
            raise ValueError("title, start_at, and timezone are required")
        if not 0 <= confidence <= 1:
            raise ValueError("confidence must be between 0 and 1")
        validate_interval(start_at, end, timezone, bool(all_day))
        return kind, title, start_at, end, 1 if all_day else 0, timezone, confidence

    def create_calendar(
        self,
        *,
        person_id: str,
        name: str,
        timezone: str,
        metadata: dict[str, Any] | None = None,
        actor: str = "owner",
    ) -> dict[str, Any]:
        person_id = str(person_id or "").strip()
        name = str(name or "").strip()
        timezone = str(timezone or "").strip()
        if not person_id or not name or not timezone:
            raise ValueError("person_id, name, and timezone are required")
        calendar_zone(timezone)
        calendar_id = "cal-" + uuid.uuid4().hex
        ts = now()
        with self._managed_connect() as c:
            c.execute(
                "INSERT INTO calendars VALUES(?,?,?,?,?,?,?,?)",
                (
                    calendar_id, person_id, name[:300], timezone[:120], "active",
                    json.dumps(metadata or {}, sort_keys=True, default=str),
                    ts, ts,
                ),
            )
            self._audit(
                c, "CALENDAR_CREATED", "calendar", calendar_id,
                actor=actor, payload={"person_id": person_id, "name": name[:300]},
            )
        return self.get_calendar(calendar_id)

    def get_calendar(self, calendar_id: str) -> dict[str, Any]:
        with self._managed_connect() as c:
            row = c.execute(
                "SELECT * FROM calendars WHERE calendar_id=?",
                (calendar_id,),
            ).fetchone()
            if row is None:
                raise KeyError(calendar_id)
        item = dict(row)
        item["metadata"] = self._decode(item.pop("metadata_json"))
        return item

    def batch_capacity_preview(self) -> dict[str, Any]:
        """Observe local capacity without selecting cleanup or claiming reservation.

        A conservative estimate for one bounded plain-event unit, not a
        physical quota or SQLite worst-case guarantee. No records enumerated,
        no eligibility inferred, no deletion or other authority conferred.
        """
        result = {"schema":"MSC-CALENDAR-BATCH-CAPACITY-1.0", "status":"held",
                  "reason":"disk_capacity_observation_unavailable",
                  "required_reserve_bytes":BATCH_DISK_RESERVE_BYTES,
                  "observed_available_bytes":None, "required_available_bytes":None,
                  "existing_store_bytes":None, "observed_sidecar_bytes":None,
                  "estimated_pending_write_bytes":None,
                  "retention_eligible_bytes":None, "deletion_authorized":False,
                  "space_reserved":False, "physical_capacity_guaranteed":False,
                  "grants_authority":False}
        def size(path, *, required=False):
            try:
                item = path.lstat()
            except FileNotFoundError:
                if required:
                    raise
                return 0
            if not stat.S_ISREG(item.st_mode) or item.st_nlink != 1:
                raise ValueError("invalid_calendar_capacity_object")
            return item.st_size
        try:
            main = size(self.db_path, required=True)
            sidecars = sum(size(Path(str(self.db_path) + extension))
                           for extension in ("-wal", "-journal", "-shm"))
            free = shutil.disk_usage(self.db_path.parent).free
            if type(free) is not int or free < 0:
                raise ValueError("invalid_calendar_capacity")
            estimate = max(BATCH_MIN_WRITE_ESTIMATE,
                           2 * (main + sidecars) + BATCH_FIXED_WRITE_OVERHEAD)
            required = BATCH_DISK_RESERVE_BYTES + estimate
        except (OSError, ValueError, TypeError):
            return result
        return {**result, "status":"admitted" if free >= required else "held",
                "reason":None if free >= required else "disk_reserve_insufficient",
                "observed_available_bytes":free, "required_available_bytes":required,
                "existing_store_bytes":main, "observed_sidecar_bytes":sidecars,
                "estimated_pending_write_bytes":estimate}

    def add_event(
        self,
        *,
        calendar_id: str,
        person_id: str,
        event_kind: str,
        title: str,
        start_at: str,
        timezone: str,
        source_kind: str,
        source_ref: str,
        description: str = "",
        end_at: str | None = None,
        all_day: bool = False,
        location: str | None = None,
        recurrence_rule: str | None = None,
        status: str = "confirmed",
        source_sha256: str | None = None,
        confidence: float = 1.0,
        metadata: dict[str, Any] | None = None,
        supersedes_id: str | None = None,
        participants: list[dict[str, Any]] | None = None,
        actor: str = "owner",
        _batch_deadline=None,
        _batch_receipt_only: bool = False,
        _review_connection: sqlite3.Connection | None = None,
    ) -> dict[str, Any]:
        # Preserve the exact requested plain projection before normalization;
        # check it within the same transaction as the event and audit receipt.
        batch_expected = ({"calendar_id": calendar_id, "person_id": person_id,
                           "source_kind": source_kind, "source_ref": source_ref,
                           "title": title, "start_at": start_at, "timezone": timezone}
                          if _batch_receipt_only else None)
        (
            kind, title, start_at, end_at, all_day_int, timezone, confidence
        ) = self._event_fields(
            event_kind=event_kind,
            title=title,
            start_at=start_at,
            end_at=end_at,
            all_day=all_day,
            timezone=timezone,
            confidence=confidence,
        )
        status = str(status or "").strip().lower()
        source_kind = str(source_kind or "").strip().lower()
        source_ref = str(source_ref or "").strip()
        person_id = str(person_id or "").strip()
        if status not in EVENT_STATUSES:
            raise ValueError("unsupported event status")
        if not person_id or not source_kind or not source_ref:
            raise ValueError("person_id, source_kind, and source_ref are required")
        if len(source_ref)>1200:
            raise ValueError("calendar source reference exceeds stored length")

        event_id = "cal-event-" + uuid.uuid4().hex
        ts = now()
        if _review_connection is not None:
            if _batch_deadline is not None or _batch_receipt_only or not _review_connection.in_transaction:
                raise ValueError("invalid calendar review transaction")
            # Candidate review owns this transaction and its rollback.
            connection = nullcontext(_review_connection)
        else:
            connection = (self._managed_connect() if _batch_deadline is None
                          else self._managed_connect(deadline=_batch_deadline))
        with connection as c:
            if _review_connection is None:
                c.execute("BEGIN IMMEDIATE")
            calendar = c.execute(
                "SELECT person_id,timezone FROM calendars WHERE calendar_id=? AND status='active'",
                (calendar_id,),
            ).fetchone()
            if calendar is None:
                raise KeyError(calendar_id)
            if calendar["person_id"] != person_id:
                raise ValueError("event person must match calendar owner")

            existing = c.execute(
                """
                SELECT * FROM events
                WHERE source_kind=? AND source_ref=? AND status!='superseded'
                """,
                (source_kind, source_ref),
            ).fetchone()
            if existing is not None:
                # Source identity is globally unique in the existing schema,
                # but a replay receipt belongs to its exact calendar/person.
                # Hold cross-scope conflicts, without returning the other row
                # or creating a second record under the same source identity.
                if existing["calendar_id"] != calendar_id or existing["person_id"] != person_id:
                    raise ValueError("calendar_event_source_scope_conflict")
                if _batch_receipt_only:
                    return self._batch_event_receipt(c, existing, actor, True, batch_expected)
                required = {
                    "event_kind":kind,"title":title[:500],"start_at":start_at,"end_at":end_at,
                    "all_day":all_day_int,"timezone":timezone[:120],"status":status,"confidence":confidence,
                    "supersedes_id":supersedes_id,
                }
                supplied = {
                    "description":str(description)[:8000] if description else None,
                    "location":str(location)[:1000] if location else None,
                    "recurrence_rule":str(recurrence_rule)[:1000] if recurrence_rule else None,
                    "source_sha256":str(source_sha256).lower()[:128] if source_sha256 else None,
                    "metadata_json":json.dumps(metadata,sort_keys=True,default=str) if metadata is not None else None,
                }
                if (any(existing[key]!=value for key,value in required.items()) or
                        any(value is not None and existing[key]!=value for key,value in supplied.items())):
                    raise ValueError("calendar_event_source_conflict")
                if participants is not None:
                    expected=sorted(self._participant_values(participants), key=lambda row:(row[3],row[0]))
                    observed=[tuple(row) for row in c.execute(
                        "SELECT participant_key,person_id,display_name,role,response_status,source "
                        "FROM event_participants WHERE event_id=? ORDER BY role,participant_key",
                        (existing["event_id"],)).fetchall()]
                    if expected!=observed:
                        raise ValueError("calendar_event_source_conflict")
                return self._event_detail(c, existing, deduplicated=True)
            if c.execute(
                "SELECT 1 FROM events WHERE source_kind=? AND source_ref=? AND status='superseded' LIMIT 1",
                (source_kind,source_ref),
            ).fetchone() is not None:
                raise ValueError("historical calendar source requires review")

            # Batch units already hold the writer reservation, and a verified
            # replay has returned above without requiring new capacity. Hold
            # before the first new effect; never attempt cleanup to make room.
            if _batch_receipt_only:
                capacity = self.batch_capacity_preview()
                if capacity["status"] != "admitted":
                    raise BatchCapacityHeld(capacity)

            if supersedes_id:
                prior = c.execute(
                    "SELECT calendar_id,person_id,status FROM events WHERE event_id=?",
                    (supersedes_id,),
                ).fetchone()
                if prior is None:
                    raise KeyError(supersedes_id)
                if prior["calendar_id"] != calendar_id or prior["person_id"] != person_id:
                    raise ValueError("superseded event must share calendar and person")
                if prior["status"] == "superseded":
                    raise ValueError("event is already superseded")

            c.execute(
                """
                INSERT INTO events(
                    event_id,calendar_id,person_id,event_kind,title,description,
                    start_at,end_at,all_day,timezone,location,recurrence_rule,
                    status,source_kind,source_ref,source_sha256,confidence,
                    metadata_json,supersedes_id,created_at,updated_at
                ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                """,
                (
                    event_id, calendar_id, person_id, kind, title[:500],
                    str(description or "")[:8000], start_at, end_at,
                    all_day_int, timezone[:120],
                    str(location)[:1000] if location else None,
                    str(recurrence_rule)[:1000] if recurrence_rule else None,
                    status, source_kind, source_ref[:1200],
                    str(source_sha256).lower()[:128] if source_sha256 else None,
                    confidence,
                    json.dumps(metadata or {}, sort_keys=True, default=str),
                    supersedes_id, ts, ts,
                ),
            )
            if supersedes_id:
                c.execute(
                    "UPDATE events SET status='superseded',updated_at=? WHERE event_id=?",
                    (ts, supersedes_id),
                )
                self._audit(
                    c, "EVENT_SUPERSEDED", "event", supersedes_id,
                    actor=actor, payload={"replacement_event_id": event_id},
                )
            self._replace_participants(c, event_id, participants or [], ts)
            self._audit(
                c, "EVENT_RECORDED", "event", event_id,
                actor=actor,
                payload={
                    "person_id": person_id,
                    "event_kind": kind,
                    "source_kind": source_kind,
                    "source_ref": source_ref,
                    "supersedes_id": supersedes_id,
                },
            )
            row = c.execute(
                "SELECT * FROM events WHERE event_id=?",
                (event_id,),
            ).fetchone()
            if _batch_receipt_only:
                return self._batch_event_receipt(c, row, actor, False, batch_expected)
            return self._event_detail(c, row, deduplicated=False)

    def _cancellation_snapshot(self, c, event_id: str, person_id: str):
        row = c.execute(
            "SELECT * FROM events WHERE event_id=? AND person_id=?", (event_id, person_id),
        ).fetchone()
        if row is None:
            raise KeyError("calendar event unavailable")
        if row["status"] not in {"tentative", "confirmed"}:
            raise ValueError("calendar event is not cancellable")
        # Refuse excessively large review material before materializing
        # related records. Identifiers and SQL are fixed to this store.
        for sql in (
            "SELECT 1 FROM event_participants WHERE event_id=? LIMIT 2049",
            "SELECT 1 FROM event_reminders WHERE event_id=? AND status='active' LIMIT 2049",
            "SELECT 1 FROM event_dependencies WHERE event_id=? LIMIT 2049",
        ):
            if len(c.execute(sql,(event_id,)).fetchall())>2048:
                raise ValueError("cancellation review evidence exceeds bound")
        raw_metadata = row["metadata_json"]
        if type(raw_metadata) is not str or len(raw_metadata) > 250000:
            raise ValueError("cancellation review metadata unavailable")
        try:
            metadata = json.loads(raw_metadata)
            if type(metadata) is not dict:
                raise ValueError("invalid metadata")
            # A valid JSON object must also round-trip without nonfinite values.
            json.dumps(metadata, allow_nan=False)
        except (ValueError, TypeError, RecursionError):
            raise ValueError("cancellation review metadata unavailable") from None
        if type(row["all_day"]) is not int or row["all_day"] not in (0,1):
            raise ValueError("cancellation review all-day marker unavailable")
        calendar = c.execute(
            "SELECT calendar_id,person_id,status,timezone,updated_at FROM calendars WHERE calendar_id=?",
            (row["calendar_id"],),
        ).fetchone()
        if (calendar is None or calendar["status"]!="active" or calendar["person_id"]!=person_id
                or type(calendar["updated_at"]) is not str or not calendar["updated_at"].strip()):
            raise ValueError("cancellation review calendar unavailable")
        event = self._event_detail(c,row)
        incoming = [dict(x) for x in c.execute(
            "SELECT * FROM event_dependencies WHERE depends_on_event_id=? "
            "ORDER BY event_id,relation LIMIT 2049", (event_id,),
        ).fetchall()]
        if len(incoming)>2048 or len(event["dependencies"])>2048 or len(event["reminders"])>2048:
            raise ValueError("cancellation review evidence exceeds bound")
        digest = hashlib.sha256(json.dumps(
            {"schema":"calendar-cancellation-review-v2","event":event,"incoming_dependencies":incoming,
             "calendar":dict(calendar),"metadata_sha256":hashlib.sha256(raw_metadata.encode("utf-8")).hexdigest()},
            sort_keys=True,separators=(",",":"),ensure_ascii=True,default=str).encode("ascii")).hexdigest()
        return event, incoming, digest

    def preview_cancellation(self, *, event_id: str, person_id: str) -> dict[str, Any]:
        """Local owner review snapshot. No write or external action."""
        if not person_id:
            raise ValueError("calendar person required")
        with self._managed_connect(audit_read=True) as c:
            c.execute("BEGIN")
            event,incoming,digest=self._cancellation_snapshot(c,event_id,person_id)
        return {"status":"ready_for_review","event_id":event_id,"review_sha256":digest,
            "active_reminders":len(event["reminders"]),
            "outgoing_dependencies":len(event["dependencies"]),
            "incoming_dependencies":len(incoming),"event_changed":False,"external_action":False}

    def cancel_reviewed_event(self, *, event_id: str, person_id: str,
                              expected_review_sha256: str, confirm: bool,
                              actor: str) -> dict[str, Any]:
        """Record a cancelled successor under an exact locally reviewed snapshot."""
        if confirm is not True or not isinstance(expected_review_sha256,str) or not AUDIT_SHA.fullmatch(expected_review_sha256):
            raise ValueError("explicit exact cancellation review required")
        if not isinstance(actor,str) or not actor.strip() or not person_id:
            raise ValueError("calendar cancellation reviewer and person required")
        with self._managed_connect() as c:
            c.execute("BEGIN IMMEDIATE")
            event,_,digest=self._cancellation_snapshot(c,event_id,person_id)
            if digest != expected_review_sha256:
                raise ValueError("cancellation review evidence changed")
            replacement=self.add_event(
                calendar_id=event["calendar_id"],person_id=person_id,
                event_kind=event["event_kind"],title=event["title"],description=event["description"],
                start_at=event["start_at"],end_at=event["end_at"],all_day=event["all_day"],
                timezone=event["timezone"],location=event["location"],recurrence_rule=event["recurrence_rule"],
                status="cancelled",source_kind="calendar_cancellation",source_ref="cancel:"+event_id+":"+digest,
                source_sha256=None,confidence=event["confidence"],
                metadata={"superseded_metadata":event["metadata"],"cancellation_review_sha256":digest},
                supersedes_id=event_id,participants=event["participants"],actor=actor,
                _review_connection=c,
            )
            if replacement["deduplicated"]:
                raise ValueError("cancellation recovery review required")
        return {"status":"cancelled","event":replacement,"external_action":False}

    def _correction_plan(self,c,event_id,person_id,changes):
        """Build exact manual correction evidence from a current local snapshot."""
        allowed={"title","start_at","end_at","all_day","timezone","location"}
        if type(changes) is not dict or not changes or not set(changes)<=allowed:
            raise ValueError("explicit supported correction fields required")
        if changes.get("all_day",False) is not True and changes.get("all_day",False) is not False:
            raise ValueError("explicit all-day marker required")
        event,incoming,prior_digest=self._cancellation_snapshot(c,event_id,person_id)
        if event["recurrence_rule"]:
            raise ValueError("recurring event requires separate recurrence review")
        original={key:event[key] for key in sorted(allowed)}
        proposed={**original,**changes}
        title,location=proposed["title"],proposed["location"]
        if (type(title) is not str or not title.strip() or title!=title.strip() or len(title)>500
                or (location is not None and (type(location) is not str or not location.strip()
                    or location!=location.strip() or len(location)>1000))):
            raise ValueError("bounded explicit correction text required")
        for key in ("start_at","timezone"):
            value=proposed[key]
            if type(value) is not str or not value or len(value)>120:
                raise ValueError("bounded explicit time fields required")
        if proposed["end_at"] is not None and (type(proposed["end_at"]) is not str or len(proposed["end_at"])>120):
            raise ValueError("bounded explicit time fields required")
        if proposed==original:
            raise ValueError("correction has no changed fact")
        validate_interval(proposed["start_at"],proposed["end_at"],proposed["timezone"],proposed["all_day"])
        digest=hashlib.sha256(json.dumps({"schema":"calendar-correction-review-v1","prior":prior_digest,
                                         "proposed":proposed},sort_keys=True,separators=(",",":"),
                                        ensure_ascii=True).encode("ascii")).hexdigest()
        return event,incoming,proposed,digest

    def preview_event_correction(self, *, event_id: str, person_id: str, changes: dict) -> dict:
        """Local read-only preview for an explicitly selected non-recurring event."""
        if type(person_id) is not str or not person_id.strip():
            raise ValueError("calendar person required")
        with self._managed_connect(audit_read=True) as c:
            c.execute("BEGIN")
            event,incoming,proposed,digest=self._correction_plan(c,event_id,person_id,changes)
        return {"status":"ready_for_review","event_id":event_id,"review_sha256":digest,"proposed":proposed,
                "active_reminders":len(event["reminders"]),"outgoing_dependencies":len(event["dependencies"]),
                "incoming_dependencies":len(incoming),"event_changed":False,"external_action":False}

    def correct_reviewed_event(self, *, event_id: str, person_id: str, changes: dict,
                               expected_review_sha256: str, confirm: bool, actor: str) -> dict:
        """Record a manually reviewed successor; no invitation or dependency reassignment."""
        if (confirm is not True or type(expected_review_sha256) is not str or
                not AUDIT_SHA.fullmatch(expected_review_sha256) or type(person_id) is not str or not person_id.strip()
                or type(actor) is not str or not actor.strip() or len(actor)>200):
            raise ValueError("explicit exact correction review required")
        with self._managed_connect() as c:
            c.execute("BEGIN IMMEDIATE")
            event,_,proposed,digest=self._correction_plan(c,event_id,person_id,changes)
            if digest!=expected_review_sha256:
                raise ValueError("correction review evidence changed")
            replacement=self.add_event(
                calendar_id=event["calendar_id"],person_id=person_id,event_kind=event["event_kind"],
                description=event["description"],status=event["status"],source_kind="calendar_correction",
                source_ref="correct:"+event_id+":"+digest,confidence=event["confidence"],
                metadata={"superseded_metadata":event["metadata"],"correction_review_sha256":digest},
                supersedes_id=event_id,participants=event["participants"],actor=actor,
                _review_connection=c,**proposed)
            if replacement["deduplicated"]:
                raise ValueError("correction recovery review required")
        return {"status":"corrected","event":replacement,"external_action":False}

    def _batch_event_receipt(self, c, event, actor, replayed, expected_projection):
        # Same transaction: require the matching recorded effect and its
        # local receipt, not merely an event row or a caller's checkpoint.
        if event is None:
            raise BatchProjectionHeld("receipt_projection_conflict")
        projection = {**dict(event), "deduplicated": replayed}
        if not _batch_projection_matches(projection, expected_projection):
            raise BatchProjectionHeld("receipt_projection_conflict")
        rows = c.execute("""
            SELECT a.*,r.previous_sha256,r.receipt_sha256
            FROM calendar_events_audit a
            LEFT JOIN calendar_audit_receipts r ON r.seq=a.seq
            WHERE a.entity_type='event' AND a.entity_id=? AND a.event_type='EVENT_RECORDED'
            ORDER BY a.seq LIMIT 2
        """, (event["event_id"],)).fetchall()
        if len(rows) != 1:
            raise ValueError("calendar_batch_receipt_unavailable")
        row = rows[0]
        prior, digest = row["previous_sha256"], row["receipt_sha256"]
        expected = {"person_id":event["person_id"], "event_kind":event["event_kind"],
                    "source_kind":event["source_kind"], "source_ref":event["source_ref"],
                    "supersedes_id":event["supersedes_id"]}
        if (type(prior) is not str or not AUDIT_SHA.fullmatch(prior)
                or type(digest) is not str or not AUDIT_SHA.fullmatch(digest)
                or digest != self._audit_digest(row, prior)
                or self._decode(row["payload_json"]) != expected or row["actor"] != actor):
            raise ValueError("calendar_batch_receipt_unavailable")
        return {**projection, "audit_receipt_sha256":digest}

    def add_event_batch(self, *, calendar_id: str, person_id: str, source_kind: str,
                        actor: str, records: list[dict[str, str]],
                        expected_batch_sha256: str | None = None) -> dict[str, Any]:
        """Manually invoked bounded internal batch of plain calendar events.

        Same existing caller authorization is required as add_event. This
        method is not a route, grant, external sync or automatic retry.
        Resume by resubmitting the identical batch with its returned digest:
        revalidate the prefix through the ordinary source replay path, never
        trust a caller-provided offset or skip uncommitted records.
        """
        def text(value, limit):
            return (type(value) is str and 0 < len(value) <= limit and
                    value == value.strip() and all(ord(ch) >= 32 for ch in value))
        if (not text(calendar_id, 200) or not text(person_id, 200)
                or not text(source_kind, 100) or source_kind != source_kind.lower()
                or not text(actor, 200) or type(records) is not list
                or not 1 <= len(records) <= BATCH_MAX_RECORDS):
            raise ValueError("calendar_batch_invalid_scope_or_size")
        limits = {"source_ref": 1200, "title": 500, "start_at": 100, "timezone": 120}
        normalized = []
        for row in records:
            if (type(row) is not dict or set(row) != set(limits)
                    or not all(text(row[key], limit) for key, limit in limits.items())):
                raise ValueError("calendar_batch_invalid_record")
            normalized.append(dict(row))
        if len({row["source_ref"] for row in normalized}) != len(normalized):
            raise ValueError("calendar_batch_duplicate_source")
        raw = json.dumps({"calendar_id":calendar_id, "person_id":person_id,
                          "source_kind":source_kind, "actor":actor, "records":normalized},
                         sort_keys=True, separators=(",",":"), ensure_ascii=True).encode("ascii")
        digest = hashlib.sha256(raw).hexdigest()
        if expected_batch_sha256 is not None and expected_batch_sha256 != digest:
            raise ValueError("calendar_batch_checkpoint_mismatch")
        receipts, reason, capacity_hold = [], None, None
        deadline = monotonic() + BATCH_MAX_SECONDS
        for index, row in enumerate(normalized):
            if monotonic() >= deadline:
                reason = "batch_budget_elapsed"
                break
            try:
                event = self.add_event(calendar_id=calendar_id, person_id=person_id,
                    source_kind=source_kind, actor=actor, event_kind="event", **row,
                    _batch_deadline=min(deadline, monotonic() + BATCH_UNIT_SECONDS),
                    _batch_receipt_only=True)
            except BatchCapacityHeld as error:
                capacity_hold = error.report
                reason = capacity_hold["reason"]
                break
            except BatchProjectionHeld:
                reason = "receipt_projection_conflict"
                break
            except (ValueError, KeyError, sqlite3.Error):
                reason = "record_held"
                break
            # Defensive caller check too; the native transaction already
            # enforced this exact predicate before leaving its write lock.
            if not _batch_projection_matches(event, {**row, "calendar_id": calendar_id,
                                                       "person_id": person_id, "source_kind": source_kind}):
                reason = "receipt_projection_conflict"
                break
            receipts.append({"index":index, "event_id":event["event_id"],
                             "replayed":event["deduplicated"],
                             "audit_receipt_sha256":event["audit_receipt_sha256"]})
        return {"schema":"MSC-CALENDAR-BATCH-1.0", "status":"complete" if reason is None else "held",
                "reason":reason, "capacity_hold":capacity_hold, "batch_sha256":digest, "receipts":receipts,
                "next_index":len(receipts), "record_count":len(normalized),
                "transaction_max_records":1, "busy_limit_ms":BATCH_BUSY_TIMEOUT_MS,
                "cooperative_unit_budget_ms":int(BATCH_UNIT_SECONDS * 1000),
                "cooperative_batch_budget_ms":int(BATCH_MAX_SECONDS * 1000),
                "grants_authority":False, "automatic_retry":False}

    @staticmethod
    def _participant_values(participants):
        values=[]
        seen: set[tuple[str, str]] = set()
        for raw in participants:
            if not isinstance(raw, dict):
                continue
            person_id = str(raw.get("person_id") or "").strip() or None
            display_name = str(raw.get("display_name") or "").strip() or None
            key = person_id or (display_name.casefold() if display_name else "")
            role = str(raw.get("role") or "participant").strip().lower()
            response = str(raw.get("response_status") or "unknown").strip().lower()
            source = str(raw.get("source") or "owner_review").strip()[:200]
            if not key:
                continue
            if role not in PARTICIPANT_ROLES:
                raise ValueError("unsupported participant role")
            if response not in RESPONSE_STATUSES:
                raise ValueError("unsupported participant response status")
            identity = (key, role)
            if identity in seen:
                continue
            seen.add(identity)
            values.append((key[:300], person_id, display_name[:300] if display_name else None, role, response, source))
        return values

    def _replace_participants(self, c, event_id: str, participants: list[dict[str, Any]], ts: str) -> None:
        for key,person_id,display_name,role,response,source in self._participant_values(participants):
            c.execute(
                "INSERT INTO event_participants(event_id,participant_key,person_id,display_name,role,"
                "response_status,source,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?,?)",
                (event_id,key,person_id,display_name,role,response,source,ts,ts),
            )

    def add_reminder(
        self,
        event_id: str,
        *,
        minutes_before: int,
        method: str = "notification",
        actor: str = "owner",
    ) -> dict[str, Any]:
        method = str(method or "").strip().lower()
        if type(minutes_before) is not int or not 0 <= minutes_before <= 2**63-1:
            raise ValueError("minutes_before must be a non-negative integer within storage bounds")
        if method not in REMINDER_METHODS:
            raise ValueError("unsupported reminder method")
        reminder_id = "cal-reminder-" + uuid.uuid4().hex
        ts = now()
        with self._managed_connect() as c:
            c.execute("BEGIN IMMEDIATE")
            if c.execute(
                "SELECT 1 FROM events WHERE event_id=? AND status IN ('tentative','confirmed')",
                (event_id,),
            ).fetchone() is None:
                raise KeyError("active calendar event unavailable")
            existing = c.execute(
                "SELECT * FROM event_reminders WHERE event_id=? AND minutes_before=? "
                "AND method=? AND status='active' LIMIT 2",
                (event_id, minutes_before, method),
            ).fetchall()
            if len(existing)>1:
                raise ValueError("duplicate historical reminders require review")
            if existing:
                return dict(existing[0])
            c.execute(
                "INSERT INTO event_reminders VALUES(?,?,?,?,?,?)",
                (reminder_id, event_id, minutes_before, method, "active", ts),
            )
            self._audit(
                c, "REMINDER_ADDED", "event", event_id,
                actor=actor,
                payload={"reminder_id": reminder_id, "minutes_before": minutes_before, "method": method},
            )
            row = c.execute(
                "SELECT * FROM event_reminders WHERE reminder_id=?",
                (reminder_id,),
            ).fetchone()
        return dict(row)

    def _dependency_check(self, c, event_id: str, depends_on_event_id: str, relation: str):
        """Read transaction snapshot; hold uncertain or cyclic dependency graphs."""
        if not isinstance(event_id, str) or not event_id or not isinstance(depends_on_event_id, str) or not depends_on_event_id:
            return "held", "event_required", None
        if event_id == depends_on_event_id:
            return "held", "dependency_cycle", None
        if not isinstance(relation, str) or not relation.strip() or len(relation) > 120:
            return "held", "invalid_relation", None
        source = c.execute("SELECT person_id,status FROM events WHERE event_id=?", (event_id,)).fetchone()
        target = c.execute("SELECT person_id,status FROM events WHERE event_id=?", (depends_on_event_id,)).fetchone()
        if source is None or target is None:
            return "held", "event_unavailable", None
        active = {"tentative", "confirmed", "completed"}
        if source["status"] not in active or target["status"] not in active:
            return "held", "event_inactive", None
        if source["person_id"] != target["person_id"]:
            return "held", "dependency_scope_review_required", None
        existing = c.execute(
            "SELECT * FROM event_dependencies WHERE event_id=? AND depends_on_event_id=? AND relation=?",
            (event_id, depends_on_event_id, relation),
        ).fetchone()
        # DFS over the existing edge direction. A shared acyclic ancestor is
        # not a cycle. Refuse a new edge if the relevant graph is incomplete,
        # exceeds the bound, or contains a pre-existing active-stack cycle.
        colors = {}
        stack = [(depends_on_event_id, False)]
        edges = 0
        while stack:
            node, departing = stack.pop()
            if departing:
                colors[node] = "finished"
                continue
            if node == event_id or colors.get(node) == "visiting":
                return "held", "dependency_cycle", None
            if colors.get(node) == "finished":
                continue
            if len(colors) >= 512:
                return "held", "dependency_graph_limit", None
            row = c.execute("SELECT person_id,status FROM events WHERE event_id=?", (node,)).fetchone()
            if row is None or row["status"] not in active or row["person_id"] != source["person_id"]:
                return "held", "dependency_graph_review_required", None
            colors[node] = "visiting"
            children = c.execute(
                "SELECT depends_on_event_id FROM event_dependencies WHERE event_id=? LIMIT ?",
                (node, 2048-edges+1),
            ).fetchall()
            edges += len(children)
            if edges > 2048:
                return "held", "dependency_graph_limit", None
            stack.append((node, True))
            stack.extend((x["depends_on_event_id"], False) for x in children)
        return ("existing" if existing else "ready_for_review"), None, existing

    def preview_dependency(self, event_id: str, depends_on_event_id: str, *,
                           relation: str = "depends_on") -> dict[str, Any]:
        """Local read-only preview; commit always independently rechecks."""
        relation = relation.strip() if isinstance(relation,str) else relation
        with self._managed_connect(audit_read=True) as c:
            c.execute("BEGIN")
            status, reason, _ = self._dependency_check(c,event_id,depends_on_event_id,relation)
        return {"status":status,"reason":reason,"dependency_created":False,"grants_authority":False}

    def add_dependency(
        self,
        event_id: str,
        depends_on_event_id: str,
        *,
        relation: str = "depends_on",
        actor: str = "owner",
    ) -> dict[str, Any]:
        relation = relation.strip() if isinstance(relation,str) else relation
        ts = now()
        with self._managed_connect() as c:
            c.execute("BEGIN IMMEDIATE")
            status, reason, existing = self._dependency_check(c,event_id,depends_on_event_id,relation)
            if status == "held":
                if reason == "event_unavailable":
                    raise KeyError("calendar dependency event unavailable")
                raise ValueError(reason)
            if existing is not None:
                return dict(existing)
            c.execute(
                "INSERT INTO event_dependencies VALUES(?,?,?,?)",
                (event_id, depends_on_event_id, relation, ts),
            )
            self._audit(
                c, "DEPENDENCY_ADDED", "event", event_id,
                actor=actor,
                payload={"depends_on_event_id": depends_on_event_id, "relation": relation},
            )
        return {
            "event_id": event_id,
            "depends_on_event_id": depends_on_event_id,
            "relation": relation,
            "created_at": ts,
        }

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
            self._managed_connect,
            prefix="cal-ingest",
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
            self._managed_connect,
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
            self._managed_connect,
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
            self._managed_connect,
            artifact_id,
            status,
            reviewer=reviewer,
            note=note,
        )

    def register_candidate(
        self,
        *,
        event_kind: str,
        title: str,
        start_at: str,
        timezone: str,
        source_kind: str,
        source_ref: str,
        person_id: str | None = None,
        end_at: str | None = None,
        all_day: bool = False,
        location: str | None = None,
        recurrence_rule: str | None = None,
        confidence: float = 0.7,
        source_sha256: str | None = None,
        payload: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        (
            kind, title, start_at, end_at, all_day_int, timezone, confidence
        ) = self._event_fields(
            event_kind=event_kind,
            title=title,
            start_at=start_at,
            end_at=end_at,
            all_day=all_day,
            timezone=timezone,
            confidence=confidence,
        )
        source_kind = str(source_kind or "").strip().lower()
        source_ref = str(source_ref or "").strip()
        if not source_kind or not source_ref:
            raise ValueError("source_kind and source_ref are required")
        candidate_person = str(person_id).strip() if person_id else None
        if len(source_ref) > 1200:
            raise ValueError("candidate source reference exceeds stored length")
        # Compare the normalized, persisted fact and provenance, not just a
        # matching source identifier. An amended source requires a new review.
        projection = {
            "event_kind": kind, "title": title[:500],
            "start_at": start_at, "end_at": end_at, "all_day": all_day_int,
            "timezone": timezone[:120], "location": str(location)[:1000] if location else None,
            "recurrence_rule": str(recurrence_rule)[:1000] if recurrence_rule else None,
            "confidence": confidence, "source_sha256": str(source_sha256).lower()[:128] if source_sha256 else None,
            "payload_json": json.dumps(payload or {}, sort_keys=True, default=str),
        }
        ts = now()
        with self._managed_connect() as c:
            c.execute("BEGIN IMMEDIATE")
            existing = c.execute(
                "SELECT * FROM calendar_candidates WHERE source_kind=? AND source_ref=?",
                (source_kind, source_ref),
            ).fetchone()
            if existing is not None:
                if existing["person_id"] != candidate_person:
                    raise ValueError("calendar_candidate_source_scope_conflict")
                if any(existing[key] != value for key, value in projection.items()):
                    raise ValueError("calendar_candidate_source_revision_conflict")
                return self._candidate_row(existing)
            candidate_id = "cal-candidate-" + uuid.uuid4().hex
            c.execute(
                """
                INSERT INTO calendar_candidates(
                    candidate_id,person_id,event_kind,title,start_at,end_at,
                    all_day,timezone,location,recurrence_rule,confidence,
                    source_kind,source_ref,source_sha256,payload_json,status,
                    reviewed_by,review_note,resulting_event_id,created_at,updated_at
                ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                """,
                (
                    candidate_id,
                    candidate_person,
                    projection["event_kind"], projection["title"], projection["start_at"],
                    projection["end_at"], projection["all_day"], projection["timezone"],
                    projection["location"], projection["recurrence_rule"], projection["confidence"],
                    source_kind, source_ref, projection["source_sha256"], projection["payload_json"],
                    "pending", None, None, None, ts, ts,
                ),
            )
            self._audit(
                c, "CANDIDATE_REGISTERED", "candidate", candidate_id,
                actor="ingest",
                payload={"source_kind": source_kind, "source_ref": source_ref},
            )
            row = c.execute(
                "SELECT * FROM calendar_candidates WHERE candidate_id=?",
                (candidate_id,),
            ).fetchone()
        return self._candidate_row(row)

    def review_candidate(
        self,
        candidate_id: str,
        action: str,
        *,
        reviewer: str,
        calendar_id: str | None = None,
        person_id: str | None = None,
        note: str = "",
    ) -> dict[str, Any]:
        action = str(action or "").strip().lower()
        reviewer = str(reviewer or "").strip()
        if action not in {"approved", "rejected", "outdated"}:
            raise ValueError("unsupported candidate review action")
        if not reviewer:
            raise ValueError("reviewer is required")
        with self._managed_connect() as c:
            # Reserve the write transaction before reading the pending state.
            # Event, decision, and audit evidence must commit together.
            c.execute("BEGIN IMMEDIATE")
            row = c.execute(
                "SELECT * FROM calendar_candidates WHERE candidate_id=?",
                (candidate_id,),
            ).fetchone()
            if row is None:
                raise KeyError(candidate_id)
            current = self._candidate_row(row)
            if current["status"] != "pending":
                raise ValueError("calendar candidate is already reviewed")
            # A review is not an implicit subject correction or repair of a
            # previously interrupted historical review. Preserve that evidence.
            requested_person = str(person_id or "").strip()
            if current.get("person_id") and requested_person and current["person_id"] != requested_person:
                raise ValueError("calendar candidate subject requires separate correction review")
            if c.execute(
                "SELECT 1 FROM events WHERE source_kind=? AND source_ref=? LIMIT 1",
                ("calendar_candidate", candidate_id),
            ).fetchone() is not None:
                raise ValueError("pending candidate already has an event; review recovery required")

            resulting_event_id = None
            if action == "approved":
                resolved_person = str(person_id or current.get("person_id") or "").strip()
                if not resolved_person or not calendar_id:
                    raise ValueError("approved calendar candidate requires person_id and calendar_id")
                payload = current.get("payload") if isinstance(current.get("payload"), dict) else {}
                event = self.add_event(
                    calendar_id=calendar_id,
                    person_id=resolved_person,
                    event_kind=current["event_kind"],
                    title=current["title"],
                    description=str(payload.get("description") or ""),
                    start_at=current["start_at"],
                    end_at=current.get("end_at"),
                    all_day=bool(current.get("all_day")),
                    timezone=current["timezone"],
                    location=current.get("location"),
                    recurrence_rule=current.get("recurrence_rule"),
                    status="confirmed",
                    source_kind="calendar_candidate",
                    source_ref=candidate_id,
                    source_sha256=current.get("source_sha256"),
                    confidence=float(current["confidence"]),
                    metadata={
                        "candidate_source_kind": current["source_kind"],
                        "candidate_source_ref": current["source_ref"],
                        "candidate_payload": payload,
                    },
                    participants=payload.get("participants") if isinstance(payload.get("participants"), list) else [],
                    actor=reviewer,
                    _review_connection=c,
                )
                if event.get("deduplicated"):
                    raise ValueError("pending candidate already has an event; review recovery required")
                resulting_event_id = event["event_id"]

            ts = now()
            c.execute(
                """
                UPDATE calendar_candidates
                SET status=?,reviewed_by=?,review_note=?,resulting_event_id=?,updated_at=?
                WHERE candidate_id=?
                """,
                (
                    action, reviewer[:200], str(note or "")[:4000],
                    resulting_event_id, ts, candidate_id,
                ),
            )
            c.execute(
                """
                INSERT INTO calendar_candidate_reviews(
                    review_id,candidate_id,action,reviewer,note,created_at
                ) VALUES(?,?,?,?,?,?)
                """,
                (
                    "cal-review-" + uuid.uuid4().hex,
                    candidate_id, action, reviewer[:200],
                    str(note or "")[:4000], ts,
                ),
            )
            self._audit(
                c, "CANDIDATE_REVIEWED", "candidate", candidate_id,
                actor=reviewer,
                payload={"action": action, "resulting_event_id": resulting_event_id},
            )
            updated = c.execute(
                "SELECT * FROM calendar_candidates WHERE candidate_id=?",
                (candidate_id,),
            ).fetchone()
        result = self._candidate_row(updated)
        if resulting_event_id:
            result["event"] = self.get_event(resulting_event_id)
        return result

    def _candidate_row(self, row) -> dict[str, Any]:
        item = dict(row)
        item["all_day"] = bool(item["all_day"])
        item["payload"] = self._decode(item.pop("payload_json"))
        return item

    def _event_detail(self, c, row, *, deduplicated: bool = False) -> dict[str, Any]:
        item = dict(row)
        item["all_day"] = bool(item["all_day"])
        item["metadata"] = self._decode(item.pop("metadata_json"))
        item["participants"] = [
            dict(x)
            for x in c.execute(
                """
                SELECT * FROM event_participants
                WHERE event_id=?
                ORDER BY role,participant_key
                """,
                (item["event_id"],),
            ).fetchall()
        ]
        item["reminders"] = [
            dict(x)
            for x in c.execute(
                """
                SELECT * FROM event_reminders
                WHERE event_id=? AND status='active'
                ORDER BY minutes_before
                """,
                (item["event_id"],),
            ).fetchall()
        ]
        item["dependencies"] = [
            dict(x)
            for x in c.execute(
                """
                SELECT * FROM event_dependencies
                WHERE event_id=? ORDER BY relation,depends_on_event_id
                """,
                (item["event_id"],),
            ).fetchall()
        ]
        item["deduplicated"] = deduplicated
        return item

    def get_event(self, event_id: str) -> dict[str, Any]:
        with self._managed_connect() as c:
            row = c.execute(
                "SELECT * FROM events WHERE event_id=?",
                (event_id,),
            ).fetchone()
            if row is None:
                raise KeyError(event_id)
            return self._event_detail(c, row)

    def preview_event_occurrences(self, *, event_id: str, person_id: str,
                                  exclude_dates: list[str] | None = None,
                                  limit: int = 128) -> dict[str, Any]:
        """Read-only projection of an explicitly selected event.

        Internal store primitive only. The caller retains authorization
        responsibility; this adds no route, writes or scheduling actions.
        """
        with self._managed_connect(audit_read=True) as c:
            row = c.execute(
                "SELECT start_at,timezone,all_day,recurrence_rule,status "
                "FROM events WHERE event_id=? AND person_id=?", (event_id, person_id),
            ).fetchone()
            if row is None:
                raise KeyError("calendar event unavailable")
            if row["status"] in {"cancelled", "superseded"}:
                raise ValueError("calendar event inactive")
            values = dict(row)
        return preview_recurrence(start=values["start_at"], zone_name=values["timezone"],
            all_day=bool(values["all_day"]), rule=values["recurrence_rule"],
            exclude_dates=exclude_dates, limit=limit)

    def preview_availability(self, *, person_id: str, start_at: str, end_at: str,
                             timezone: str, travel_buffer_minutes: int = 0) -> dict[str, Any]:
        """Read-only local availability evidence; no external schedule action."""
        if not isinstance(person_id, str) or not person_id.strip():
            raise ValueError("calendar person required")
        with self._managed_connect(audit_read=True) as c:
            c.execute("BEGIN")
            if c.execute(
                "SELECT 1 FROM calendars WHERE person_id=? AND status='active' LIMIT 1",
                (person_id,),
            ).fetchone() is None:
                raise KeyError("calendar unavailable")
            rows = c.execute(
                "SELECT start_at,end_at,timezone,all_day,recurrence_rule "
                "FROM events WHERE person_id=? AND status IN ('tentative','confirmed') "
                "ORDER BY event_id LIMIT ?", (person_id, MAX_EVENTS+1),
            ).fetchall()
        return preview_window(start=start_at,end=end_at,zone_name=timezone,
            event_rows=[dict(row) for row in rows],travel_buffer_minutes=travel_buffer_minutes)

    def review_timeline_page(self, *, person_id: str, limit: int = 25,
                             offset: int = 0, snapshot: str | None = None):
        """Read bounded timeline metadata, with explicit stale-page handling."""
        from services.storage.msc_review_page import validate_page, project_page, MAX_REVIEW_ROWS
        validate_page(person_id,limit,offset,snapshot)
        uri=self.db_path.absolute().as_uri()+"?mode=ro"
        with closing(sqlite3.connect(uri,uri=True,timeout=.5)) as c:
            c.row_factory=sqlite3.Row
            c.execute("PRAGMA query_only=ON")
            rows=c.execute("SELECT event_id,event_kind,start_at,end_at,status,updated_at,timezone,all_day "
                "FROM events WHERE person_id=? AND status!='superseded' "
                "ORDER BY start_at,event_id LIMIT ?",(person_id,MAX_REVIEW_ROWS+1)).fetchall()
        from services.calendar.msc_calendar_temporal import chronological_review
        # A truncated input cannot establish absolute chronology.
        values=[dict(row) for row in rows] if len(rows)>MAX_REVIEW_ROWS else chronological_review(rows)
        result=project_page(values,scope=["calendar","chronological-review-v2",person_id],
                            limit=limit,offset=offset,snapshot=snapshot)
        result["ordering"]="timed_instants_then_date_precision_then_held"
        return result

    def timeline(
        self,
        *,
        person_id: str,
        start_at: str | None = None,
        end_at: str | None = None,
        limit: int = 300,
    ) -> list[dict[str, Any]]:
        with self._managed_connect() as c:
            return self._timeline_rows(c, *self.timeline_query(person_id=person_id,
                start_at=start_at, end_at=end_at, limit=limit))

    @staticmethod
    def timeline_query(*, person_id: str, start_at: str | None = None,
                       end_at: str | None = None, limit: int = 300):
        """The fixed native selected timeline query, shared with fixture profiling."""
        limit = max(1, min(int(limit), 2000))
        sql = """
            SELECT * FROM events
            WHERE person_id=? AND status!='superseded'
        """
        args: list[Any] = [person_id]
        if start_at:
            sql += " AND start_at>=?"
            args.append(str(start_at))
        if end_at:
            sql += " AND start_at<=?"
            args.append(str(end_at))
        sql += " ORDER BY start_at,event_id LIMIT ?"
        args.append(limit)
        return sql, tuple(args)

    def _timeline_rows(self, c, sql, args):
        # Consume the bounded result cursor directly: the decoded result list
        # remains the same, but raw metadata/row objects are not all retained.
        return [self._event_detail(c, row) for row in c.execute(sql, tuple(args))]

    def state(self, *, person_id: str | None = None, limit: int = 100) -> dict[str, Any]:
        limit = max(1, min(int(limit), 500))
        with self._managed_connect() as c:
            c.execute("BEGIN")
            calendars = []
            rows = c.execute(
                """
                SELECT * FROM calendars
                WHERE status='active'
                """ + (" AND person_id=?" if person_id else "")
                + " ORDER BY name LIMIT ?",
                ((person_id, limit) if person_id else (limit,)),
            ).fetchall()
            for row in rows:
                item = dict(row)
                item["metadata"] = self._decode(item.pop("metadata_json"))
                calendars.append(item)
            candidates = []
            for row in c.execute(
                """
                SELECT * FROM calendar_candidates
                """ + (" WHERE person_id=?" if person_id else "")
                + " ORDER BY created_at DESC LIMIT ?",
                ((person_id, limit) if person_id else (limit,)),
            ).fetchall():
                candidates.append(self._candidate_row(row))
            if person_id:
                events = self._timeline_rows(c, *self.timeline_query(person_id=person_id, limit=limit))
                event_count = int(c.execute(
                    "SELECT COUNT(*) FROM events WHERE person_id=? AND status!='superseded'",
                    (person_id,),
                ).fetchone()[0])
            else:
                events = []
                event_count = int(c.execute(
                    "SELECT COUNT(*) FROM events WHERE status!='superseded'"
                ).fetchone()[0])
            pending = int(c.execute(
                "SELECT COUNT(*) FROM calendar_candidates WHERE status='pending'"
                + (" AND person_id=?" if person_id else ""),
                ((person_id,) if person_id else ()),
            ).fetchone()[0])
            queue_metrics = queue_baseline(c, person_id, observed_at=now())
            audit_integrity = self._audit_review(c)
            audit = []
            for row in c.execute(
                "SELECT * FROM calendar_events_audit ORDER BY seq DESC LIMIT ?",
                (limit,),
            ).fetchall():
                item = dict(row)
                item["payload"] = self._decode(item.pop("payload_json"))
                audit.append(item)
        return {
            "ok": True,
            "schema": SCHEMA,
            "capability_inventory": calendar_capability_inventory(),
            "person_id": person_id,
            "summary": {
                "calendars": len(calendars),
                "events": event_count,
                "pending_candidates": pending,
                "pending_ingest_candidates": ingest_candidate_counts(
                    self._managed_connect
                )["pending"],
            },
            "calendars": calendars,
            "events": events,
            "candidates": candidates,
            "ingest_artifact_candidates": list_ingest_candidates(
                self._managed_connect,
                status="pending",
                limit=limit,
            ),
            "audit": audit,
            "audit_integrity": audit_integrity,
            "candidate_queue_baseline": queue_metrics,
            "connection_diagnostics": self.connection_diagnostics(),
            "policy": {
                "extracted_dates_are_candidates": True,
                "candidate_owner_review_required": True,
                "corrections_use_supersession": True,
                "silent_calendar_writes": False,
                "automatic_external_calendar_actions": False,
                "ingest_artifacts_require_candidate_decode": True,
                "ingest_candidate_approval_creates_calendar_event": False,
            },
        }
