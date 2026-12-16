"""CAP-007 / CMD-008: guarded native current-day live-wall recalculation request.

Already-ingested, source-eligible packet context is required. The native
RelationalRuntimeController handles the full analytics/writeback path; this
router does not invent a separate wall engine, decode source bytes, bypass
consent, reopen a frozen day or claim the present runtime proves numeric
wall recalculation.
"""
from __future__ import annotations

import datetime as dt
import sqlite3
from typing import Any
from zoneinfo import ZoneInfo

SCHEMA = "MSC-LIVE-WALL-RECALCULATION-COMMAND-1.0"
SOURCE_CAPABILITY = "CAP-007"
AUDIT_UNIT = "LT-AUDIT-MIG-007"
COMMANDS = frozenset({"recalculate", "recalculate the live wall", "rerun live wall"})
LOCAL_ZONE = ZoneInfo("America/Chicago")


def _clean(value: Any) -> str:
    if (
        not isinstance(value, str) or not value or len(value) > 128
        or value != value.strip()
        or any(ch.isspace() or ord(ch) < 32 for ch in value)
    ):
        raise ValueError("bounded explicit identifier required")
    return value


def _instant(value: Any) -> dt.datetime:
    if not isinstance(value, str) or not value:
        raise ValueError("source timestamp missing")
    stamp = dt.datetime.fromisoformat(value.replace("Z", "+00:00"))
    if stamp.tzinfo is None or stamp.utcoffset() is None:
        raise ValueError("source timestamp timezone required")
    return stamp


def _status(*, relation_id: str, request_id: str, status: str,
            event_id: str | None = None, run_id: str | None = None,
            boot_receipt_id: str | None = None,
            writeback_receipt_id: str | None = None) -> dict[str, Any]:
    return {
        "ok": False, "schema": SCHEMA,
        "source_capability": SOURCE_CAPABILITY, "audit_unit": AUDIT_UNIT,
        "status": status, "relation_id": relation_id,
        "request_id": request_id, "source_event_id": event_id,
        "native_run_id": run_id, "boot_receipt_id": boot_receipt_id,
        "writeback_receipt_id": writeback_receipt_id,
        "live_wall_recalculation_verified": False,
        "formal_close_mutated": False if status.startswith("BLOCKED") else None,
        "source_project_parity_verified": False,
        "owner_acceptance_verified": False,
        "output_is_source_evidence": False,
        "output_source_tier": "TIER3 / MODEL-DERIVED",
    }


class LiveWallRecalculationCommand:
    def __init__(self, store: Any, runtime: Any) -> None:
        self.store, self.runtime = store, runtime
        with self.store.connect() as con:
            con.execute("""
                CREATE TABLE IF NOT EXISTS cap007_live_wall_commands (
                    relation_id TEXT NOT NULL, request_id TEXT NOT NULL,
                    event_id TEXT NOT NULL, event_sequence INTEGER NOT NULL,
                    local_date TEXT NOT NULL, prior_close_id TEXT NOT NULL,
                    prior_freeze_sha256 TEXT NOT NULL,
                    status TEXT NOT NULL, run_id TEXT,
                    boot_receipt_id TEXT, writeback_receipt_id TEXT,
                    PRIMARY KEY (relation_id, request_id),
                    UNIQUE (relation_id, event_id)
                )
            """)

    def _previous_close(self, con: Any, relation_id: str, local_date: str) -> dict[str, str] | None:
        day = (dt.date.fromisoformat(local_date) - dt.timedelta(days=1)).isoformat()
        row = con.execute("""
            SELECT e.close_id,e.snapshot_id,f.freeze_sha256
            FROM eod_closes e
            JOIN relational_formal_eod_freezes f
              ON f.close_id=e.close_id AND f.relation_id=e.relation_id
            WHERE e.relation_id=? AND e.close_date=?
              AND e.frozen=1 AND f.status='FROZEN'
            ORDER BY f.created_at DESC LIMIT 1
        """, (relation_id, day)).fetchone()
        if row is None or not row["close_id"] or not row["freeze_sha256"]:
            return None
        return dict(row)

    def execute(
        self, *, command: str, relation_id: str, event_id: str,
        request_id: str, confirmed: bool, now: dt.datetime | None = None,
    ) -> dict[str, Any]:
        if (not isinstance(command, str) or len(command) > 120
                or " ".join(command.casefold().strip().split()).rstrip(".!")
                   not in COMMANDS):
            raise ValueError("unsupported live wall recalculation phrase")
        if type(confirmed) is not bool or not confirmed:
            raise PermissionError("explicit native runtime execution acknowledgement required")
        relation_id, event_id, request_id = map(_clean, (relation_id, event_id, request_id))
        clock = now if now is not None else dt.datetime.now(LOCAL_ZONE)
        if not isinstance(clock, dt.datetime) or clock.tzinfo is None or clock.utcoffset() is None:
            raise ValueError("timezone-aware command clock required")
        local_date = clock.astimezone(LOCAL_ZONE).date().isoformat()

        self.store.get_relation(relation_id)
        with self.store.connect() as con:
            old = con.execute("""
                SELECT * FROM cap007_live_wall_commands WHERE relation_id=? AND request_id=?
            """, (relation_id, request_id)).fetchone()
            if old is not None:
                old = dict(old)
                if old["event_id"] != event_id or old["local_date"] != local_date:
                    return _status(relation_id=relation_id, request_id=request_id,
                                   event_id=event_id, status="BLOCKED_REQUEST_ID_CONFLICT")
                # A request is never executed twice automatically, even if a
                # previous native attempt had an ambiguous postcommit result.
                return _status(relation_id=relation_id, request_id=request_id,
                               event_id=event_id, status=old["status"],
                               run_id=old["run_id"],
                               boot_receipt_id=old["boot_receipt_id"],
                               writeback_receipt_id=old["writeback_receipt_id"])
            event = con.execute("""
                SELECT ingest_sequence,relation_id,event_id,source_tier,
                       event_origin,runtime_eligible,event_time,
                       available_to_engine_at
                FROM evidence_events WHERE relation_id=? AND event_id=?
            """, (relation_id, event_id)).fetchone()
            if event is None:
                return _status(relation_id=relation_id, request_id=request_id,
                               status="BLOCKED_NO_NATIVE_PACKET")
            event = dict(event)
            if (event["source_tier"] != "tier1"
                    or event["runtime_eligible"] != 1
                    or event["event_origin"] not in ("native", "migrated_legacy_source")):
                return _status(relation_id=relation_id, request_id=request_id,
                               status="BLOCKED_UNSUPPORTED_SOURCE", event_id=event_id)
            try:
                observed = _instant(event["event_time"])
                available = _instant(event["available_to_engine_at"])
            except ValueError:
                return _status(relation_id=relation_id, request_id=request_id,
                               status="BLOCKED_SOURCE_CLOCK", event_id=event_id)
            if (observed.astimezone(LOCAL_ZONE).date().isoformat() != local_date
                    or available > clock or observed > clock):
                return _status(relation_id=relation_id, request_id=request_id,
                               status="BLOCKED_SOURCE_HORIZON", event_id=event_id)
            current_seq = con.execute("""
                SELECT MAX(ingest_sequence) FROM evidence_events WHERE relation_id=?
            """, (relation_id,)).fetchone()[0]
            if current_seq != event["ingest_sequence"]:
                return _status(relation_id=relation_id, request_id=request_id,
                               status="BLOCKED_NOT_LATEST_PACKET", event_id=event_id)
            prior = self._previous_close(con, relation_id, local_date)
            if prior is None:
                return _status(relation_id=relation_id, request_id=request_id,
                               status="BLOCKED_PRIOR_FORMAL_CLOSE_UNVERIFIED", event_id=event_id)
            marker = con.execute("""
                SELECT processed_horizon_sequence FROM relational_current_day_event_registers
                WHERE relation_id=? AND local_date=?
            """, (relation_id, local_date)).fetchone()
            if marker is not None and int(marker[0]) >= int(event["ingest_sequence"]):
                return _status(relation_id=relation_id, request_id=request_id,
                               status="BLOCKED_SOURCE_ALREADY_PROCESSED", event_id=event_id)
            head = con.execute("""
                SELECT local_date FROM relational_runtime_heads WHERE relation_id=?
            """, (relation_id,)).fetchone()
            if head is not None and head[0] > local_date:
                return _status(relation_id=relation_id, request_id=request_id,
                               status="BLOCKED_RUNTIME_DAY_ROLLBACK", event_id=event_id)
            # Durable reservation before any native analytics; retries fail
            # closed if the process crashes after dispatch.
            try:
                con.execute("""
                    INSERT INTO cap007_live_wall_commands (
                      relation_id,request_id,event_id,event_sequence,
                      local_date,prior_close_id,prior_freeze_sha256,status
                    ) VALUES (?,?,?,?,?,?,?,?)
                """, (relation_id,request_id,event_id,int(event["ingest_sequence"]),
                      local_date,prior["close_id"],prior["freeze_sha256"],
                      "NATIVE_EXECUTION_RESERVED_UNVERIFIED"))
            except sqlite3.IntegrityError:
                return _status(relation_id=relation_id, request_id=request_id,
                               status="BLOCKED_DUPLICATE_PACKET_REQUEST", event_id=event_id)
        try:
            result = self.runtime.cold_start(
                relation_id, local_date=local_date,
                mode="cap007_live_wall_recalculation_command",
                metadata={"source_capability": SOURCE_CAPABILITY,
                          "audit_unit": AUDIT_UNIT,
                          "source_event_id": event_id,
                          "source_event_sequence": int(event["ingest_sequence"]),
                          "operator_acknowledged": True,
                          "native_wall_parity_verified": False},
            )
            run = result.get("run") if isinstance(result, dict) else None
            verification = result.get("verification") if isinstance(result, dict) else None
            passed = (
                isinstance(run, dict)
                and result.get("ok") is True
                and isinstance(verification, dict)
                and verification.get("ok") is True
                and run.get("relation_id") == relation_id
                and run.get("local_date") == local_date
                and run.get("status") == "PASS"
                and type(run.get("source_horizon_sequence")) is int
                and run["source_horizon_sequence"] == int(event["ingest_sequence"])
                and isinstance(run.get("run_id"), str) and bool(run["run_id"])
                and isinstance(run.get("boot_receipt_id"), str)
                and bool(run["boot_receipt_id"])
                and isinstance(run.get("writeback_receipt_id"), str)
                and bool(run["writeback_receipt_id"])
            )
            with self.store.connect() as con:
                new_close = self._previous_close(con, relation_id, local_date)
            if new_close != prior:
                passed = False  # Do not claim formal state preservation.
            status = (
                "NATIVE_RUNTIME_PASS_WALL_UNVERIFIED"
                if passed else "NATIVE_RUNTIME_RESULT_UNVERIFIED"
            )
        except Exception:
            run, status = None, "NATIVE_RUNTIME_FAILED_UNVERIFIED"
        with self.store.connect() as con:
            con.execute("""
                UPDATE cap007_live_wall_commands
                SET status=?,run_id=?,boot_receipt_id=?,writeback_receipt_id=?
                WHERE relation_id=? AND request_id=?
                  AND status='NATIVE_EXECUTION_RESERVED_UNVERIFIED'
            """, (status,run.get("run_id") if run else None,
                  run.get("boot_receipt_id") if run else None,
                  run.get("writeback_receipt_id") if run else None,
                  relation_id, request_id))
        return _status(
            relation_id=relation_id, request_id=request_id, event_id=event_id,
            status=status, run_id=run.get("run_id") if run else None,
            boot_receipt_id=run.get("boot_receipt_id") if run else None,
            writeback_receipt_id=run.get("writeback_receipt_id") if run else None,
        )
