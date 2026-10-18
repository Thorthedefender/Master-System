"""CAP-242: durable pending-live-validation evidence *status*, not acceptance.

Append-only observation history, operator-only local CLI writes. No automated
live telemetry polling, test runs, approval, migration-freeze changes, or claim
that a manually reported observation is authentic/verified. GET API returns
bounded status metadata only. Human identity/owner authorization is NOT proven
by a self-acknowledgement; higher-trust workflow remains out of scope.
"""
from __future__ import annotations

import argparse
from contextlib import contextmanager
from datetime import datetime, timezone
import json
from pathlib import Path
import re
import sqlite3
import uuid
from typing import Any, Iterator, Mapping

from services.storage.msc_sqlite import durable_connect
from services.system.msc_local_fault_router import route_local_fault

SCHEMA = "MSC-PENDING-LIVE-VALIDATION-1.0"
ERROR = "MSC-PENDING-LIVE-VALIDATION-242"
SOURCE_CAPABILITY = "CAP-242"
AUDIT_UNIT = "LT-AUDIT-MIG-242"
KINDS = frozenset({"SIGNAL_REPORTED", "NO_SIGNAL_REPORTED", "SOURCE_UNAVAILABLE", "CONFLICTING_REPORT"})
STATES = frozenset({"PENDING_LIVE", "OBSERVATION_RECORDED_UNVERIFIED", "DEFERRED_PENDING_LIVE"})
SAFE_ID = re.compile(r"^plv-[0-9a-f]{32}$")


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


class PendingLiveValidationStore:
    """Separate MSC-owned SQLite state, never tied to evidence/consent DB writes."""

    def __init__(self, db_path: Path | str) -> None:
        self.db_path = Path(db_path)
        with self._connect() as c:
            c.executescript("""
                CREATE TABLE IF NOT EXISTS pending_live_validations (
                    case_id TEXT PRIMARY KEY,
                    subsystem TEXT NOT NULL,
                    fault_kind TEXT NOT NULL,
                    reproduction_claim TEXT NOT NULL,
                    local_owner TEXT NOT NULL,
                    state TEXT NOT NULL,
                    registered_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    observation_count INTEGER NOT NULL DEFAULT 0,
                    last_observation_kind TEXT,
                    source_verification_state TEXT NOT NULL DEFAULT 'UNKNOWN'
                );
                CREATE TABLE IF NOT EXISTS pending_live_validation_events (
                    event_id TEXT PRIMARY KEY,
                    case_id TEXT NOT NULL,
                    sequence_number INTEGER NOT NULL,
                    event_kind TEXT NOT NULL,
                    category TEXT NOT NULL,
                    recorded_at TEXT NOT NULL,
                    FOREIGN KEY(case_id) REFERENCES pending_live_validations(case_id),
                    UNIQUE(case_id,sequence_number)
                );
                CREATE INDEX IF NOT EXISTS idx_plv_cases_updated
                    ON pending_live_validations(updated_at DESC,case_id);
                CREATE INDEX IF NOT EXISTS idx_plv_event_case
                    ON pending_live_validation_events(case_id,sequence_number);
            """)

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        conn = durable_connect(self.db_path)
        try:
            with conn:
                yield conn
        finally:
            conn.close()

    @staticmethod
    def _require_ack(ack: bool) -> None:
        if ack is not True or type(ack) is not bool:
            raise PermissionError(ERROR + ": explicit local operator acknowledgement required")

    @staticmethod
    def _case_id(value: Any) -> str:
        if not isinstance(value, str) or not SAFE_ID.fullmatch(value):
            raise ValueError(ERROR + ": invalid case id")
        return value

    @staticmethod
    def _public(row: sqlite3.Row | Mapping[str, Any]) -> dict[str, Any]:
        value = dict(row)
        return {
            "case_id": value["case_id"],
            "subsystem": value["subsystem"],
            "fault_kind": value["fault_kind"],
            "local_owner": value["local_owner"],
            "reproduction_claim": value["reproduction_claim"],
            "status": value["state"],
            "registered_at": value["registered_at"],
            "updated_at": value["updated_at"],
            "observation_count": value["observation_count"],
            "last_observation_kind": value["last_observation_kind"],
            "source_verification_state": value["source_verification_state"],
            "source_project_parity_verified": False,
            "live_validation_verified": False,
            "owner_approval_verified": False,
            "cross_regression_accepted": False,
            "migration_freeze_cleared": False,
            "fault_closed": False,
        }

    def register_pending(
        self, request: Mapping[str, Any], *, operator_acknowledged: bool = False,
    ) -> dict[str, Any]:
        self._require_ack(operator_acknowledged)
        route = route_local_fault(request)
        if route["manual_triage_required"]:
            raise ValueError(ERROR + ": unknown fault requires manual triage")
        # Retain only CAP-238 enumerated labels; no raw source descriptions,
        # payloads, identities, hashes, secrets, or claimed PASS can be written.
        case_id, ts = "plv-" + uuid.uuid4().hex, _now()
        with self._connect() as c:
            c.execute("""
                INSERT INTO pending_live_validations (
                    case_id,subsystem,fault_kind,reproduction_claim,local_owner,
                    state,registered_at,updated_at
                ) VALUES (?,?,?,?,?,?,?,?)
            """, (
                case_id, route["subsystem"], route["fault_kind"],
                route["reproduction_claim"], route["local_owner"],
                "PENDING_LIVE", ts, ts,
            ))
            c.execute("""
                INSERT INTO pending_live_validation_events (
                    event_id,case_id,sequence_number,event_kind,category,recorded_at
                ) VALUES (?,?,?,?,?,?)
            """, ("plv-event-" + uuid.uuid4().hex, case_id, 1,
                  "REGISTERED_PENDING", "PENDING_LIVE", ts))
        return self.get(case_id)

    def record_observation(
        self, case_id: str, observation_kind: str,
        *, operator_acknowledged: bool = False,
    ) -> dict[str, Any]:
        self._require_ack(operator_acknowledged)
        key = self._case_id(case_id)
        if not isinstance(observation_kind, str) or observation_kind not in KINDS:
            raise ValueError(ERROR + ": invalid observation category")
        ts = _now()
        with self._connect() as c:
            c.execute("BEGIN IMMEDIATE")
            prior = c.execute(
                "SELECT * FROM pending_live_validations WHERE case_id=?", (key,),
            ).fetchone()
            if prior is None:
                raise KeyError("pending_live_validation_not_found")
            new_state = (
                "OBSERVATION_RECORDED_UNVERIFIED"
                if observation_kind in {"SIGNAL_REPORTED", "CONFLICTING_REPORT"}
                else "PENDING_LIVE"
            )
            # History may contain deferrals as well as observations. Always
            # number against the event ledger, not the observation counter.
            seq = c.execute(
                "SELECT COALESCE(MAX(sequence_number),0)+1 "
                "FROM pending_live_validation_events WHERE case_id=?",
                (key,),
            ).fetchone()[0]
            c.execute("""
                INSERT INTO pending_live_validation_events (
                    event_id,case_id,sequence_number,event_kind,category,recorded_at
                ) VALUES (?,?,?,?,?,?)
            """, ("plv-event-" + uuid.uuid4().hex, key, int(seq),
                  "OBSERVATION_DECLARED_UNVERIFIED", observation_kind, ts))
            c.execute("""
                UPDATE pending_live_validations
                SET state=?,updated_at=?,observation_count=observation_count+1,
                    last_observation_kind=?
                WHERE case_id=?
            """, (new_state, ts, observation_kind, key))
        return self.get(key)

    def defer_pending(
        self, case_id: str, reason: str,
        *, operator_acknowledged: bool = False,
    ) -> dict[str, Any]:
        self._require_ack(operator_acknowledged)
        key = self._case_id(case_id)
        if reason not in {"OWNER_HOLD", "SOURCE_GAP", "SCHEDULING_HOLD"}:
            raise ValueError(ERROR + ": invalid defer reason")
        ts = _now()
        with self._connect() as c:
            c.execute("BEGIN IMMEDIATE")
            prior = c.execute(
                "SELECT observation_count FROM pending_live_validations WHERE case_id=?",
                (key,),
            ).fetchone()
            if prior is None:
                raise KeyError("pending_live_validation_not_found")
            seq = c.execute(
                "SELECT COALESCE(MAX(sequence_number),0)+1 FROM pending_live_validation_events WHERE case_id=?",
                (key,),
            ).fetchone()[0]
            c.execute("""
                INSERT INTO pending_live_validation_events (
                    event_id,case_id,sequence_number,event_kind,category,recorded_at
                ) VALUES (?,?,?,?,?,?)
            """, ("plv-event-" + uuid.uuid4().hex, key, int(seq),
                  "DEFERRED_PENDING", reason, ts))
            c.execute("""
                UPDATE pending_live_validations SET state=?,updated_at=? WHERE case_id=?
            """, ("DEFERRED_PENDING_LIVE", ts, key))
        return self.get(key)

    def get(self, case_id: str) -> dict[str, Any]:
        key = self._case_id(case_id)
        with self._connect() as c:
            row = c.execute(
                "SELECT * FROM pending_live_validations WHERE case_id=?", (key,)
            ).fetchone()
        if row is None:
            raise KeyError("pending_live_validation_not_found")
        return self._public(row)

    def history(self, case_id: str, *, limit: int = 100) -> list[dict[str, Any]]:
        key = self._case_id(case_id)
        if type(limit) is not int or not 1 <= limit <= 200:
            raise ValueError(ERROR + ": invalid history limit")
        self.get(key)
        with self._connect() as c:
            rows = c.execute("""
                SELECT sequence_number,event_kind,category,recorded_at
                FROM pending_live_validation_events
                WHERE case_id=? ORDER BY sequence_number DESC LIMIT ?
            """, (key, limit)).fetchall()
        return [dict(row) for row in rows]

    def state(self, *, limit: int = 100) -> dict[str, Any]:
        if type(limit) is not int or not 1 <= limit <= 200:
            raise ValueError(ERROR + ": invalid limit")
        with self._connect() as c:
            rows = c.execute("""
                SELECT * FROM pending_live_validations
                ORDER BY updated_at DESC,case_id DESC LIMIT ?
            """, (limit,)).fetchall()
            count = c.execute(
                "SELECT COUNT(*) FROM pending_live_validations"
            ).fetchone()[0]
        records = [self._public(row) for row in rows]
        return {
            "ok": True, "schema": SCHEMA,
            "source_capability": SOURCE_CAPABILITY, "audit_unit": AUDIT_UNIT,
            "status": "PENDING_OR_REVIEW_ONLY",
            "record_count": len(records),
            "total_record_count": int(count),
            "bounded": True,
            "items": records,
            "live_validation_executed": False,
            "live_validation_verified": False,
            "owner_approval_verified": False,
            "migration_freeze_cleared": False,
            "github_actions_started": False,
            "write_authority": "LOCAL_EXPLICIT_OPERATOR_ACKNOWLEDGEMENT_ONLY",
            "uncertainty": (
                "All reported observations are self-declared and remain "
                "unverified. No native live telemetry was queried, tests "
                "executed, approvals granted or defects cleared."
            ),
        }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="CAP-242 pending live validation ledger")
    parser.add_argument("--database", required=True)
    parser.add_argument("--operator-acknowledged", action="store_true")
    command = parser.add_subparsers(dest="command", required=True)
    register = command.add_parser("register")
    for k in ("subsystem", "fault-kind", "reproduction"):
        register.add_argument("--" + k, required=True)
    observe = command.add_parser("observe")
    observe.add_argument("--case-id", required=True)
    observe.add_argument("--observation-kind", required=True)
    defer = command.add_parser("defer")
    defer.add_argument("--case-id", required=True)
    defer.add_argument("--reason", required=True)
    command.add_parser("list")
    args = parser.parse_args(argv)
    try:
        db = PendingLiveValidationStore(args.database)
        if args.command == "register":
            result = db.register_pending({
                "subsystem": args.subsystem,
                "fault_kind": args.fault_kind,
                "reproduction": args.reproduction,
            }, operator_acknowledged=args.operator_acknowledged)
        elif args.command == "observe":
            result = db.record_observation(
                args.case_id, args.observation_kind,
                operator_acknowledged=args.operator_acknowledged)
        elif args.command == "defer":
            result = db.defer_pending(
                args.case_id, args.reason,
                operator_acknowledged=args.operator_acknowledged)
        else:
            result = db.state()
        print(json.dumps(result, sort_keys=True))
        return 0
    except (ValueError, KeyError, PermissionError):
        print(json.dumps({"ok": False, "schema": SCHEMA,
                          "error": "pending_live_validation_request_rejected"}))
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
