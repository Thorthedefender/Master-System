"""CAP-243 MSC PR33 migration-freeze *defect register*, not a freeze controller.

Persist fault classifications, conservative freeze-hold recommendations and
append-only declared review events. This component cannot modify an actual
deployment/migration freeze, verify a repair, approve an owner decision, or
grant release. Self-acknowledged CLI writes are not authenticated approvals.
Read-only HTTP only; no GitHub Actions, tests, shell or live telemetry.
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
from services.system.msc_pending_live_validation import PendingLiveValidationStore

SCHEMA = "MSC-MIGRATION-FREEZE-DEFECT-REGISTER-1.0"
ERROR = "MSC-MIGRATION-FREEZE-243"
SOURCE_CAPABILITY = "CAP-243"
AUDIT_UNIT = "LT-AUDIT-MIG-243"
DEFECT_ID = re.compile(r"^mfd-[0-9a-f]{32}$")
PENDING_ID = re.compile(r"^plv-[0-9a-f]{32}$")
SEVERITIES = frozenset({"REVIEW_REQUIRED", "BLOCKER", "CRITICAL"})
REVIEWS = frozenset({
    "INVESTIGATION_STARTED", "FIX_REPORTED_UNVERIFIED",
    "FOCUSED_REGRESSION_REPORTED_UNVERIFIED",
    "CROSS_REGRESSION_REPORTED_UNVERIFIED",
    "PENDING_LIVE_VALIDATION_REPORTED",
    "SOURCE_GAP_REPORTED", "OWNER_HOLD_REPORTED",
})
HELD_STATES = frozenset({
    "BLOCKING_PENDING_OWNER_REVIEW",
    "BLOCKING_UNDER_INVESTIGATION",
    "BLOCKING_PENDING_LIVE_VALIDATION",
})
RELEASE_OBLIGATIONS = (
    "source_grounded_reproduction", "pin_matched_focused_fixture_and_result",
    "cross_regression_side_effect_review", "independent_live_validation",
    "owner_authenticated_acceptance", "migration_freeze_release_authorization",
)


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


class MigrationFreezeDefectRegister:
    """A separate SQLite registry; it never writes source/evidence or freeze state."""

    def __init__(self, db_path: str | Path) -> None:
        self.db_path = Path(db_path)
        with self._connect() as c:
            c.executescript("""
                CREATE TABLE IF NOT EXISTS migration_freeze_defects (
                    defect_id TEXT PRIMARY KEY,
                    subsystem TEXT NOT NULL,
                    fault_kind TEXT NOT NULL,
                    reproduction_claim TEXT NOT NULL,
                    local_owner TEXT NOT NULL,
                    severity TEXT NOT NULL,
                    state TEXT NOT NULL,
                    freeze_scope TEXT NOT NULL,
                    pending_case_id TEXT,
                    registered_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    review_count INTEGER NOT NULL DEFAULT 0,
                    CHECK(severity IN ('REVIEW_REQUIRED','BLOCKER','CRITICAL')),
                    CHECK(state IN (
                        'BLOCKING_PENDING_OWNER_REVIEW',
                        'BLOCKING_UNDER_INVESTIGATION',
                        'BLOCKING_PENDING_LIVE_VALIDATION'
                    ))
                );
                CREATE TABLE IF NOT EXISTS migration_freeze_defect_events (
                    event_id TEXT PRIMARY KEY,
                    defect_id TEXT NOT NULL,
                    ordinal INTEGER NOT NULL,
                    event_kind TEXT NOT NULL,
                    category TEXT NOT NULL,
                    recorded_at TEXT NOT NULL,
                    FOREIGN KEY(defect_id) REFERENCES migration_freeze_defects(defect_id),
                    UNIQUE(defect_id,ordinal)
                );
                CREATE INDEX IF NOT EXISTS idx_freeze_defects_updated
                    ON migration_freeze_defects(updated_at DESC,defect_id DESC);
                CREATE INDEX IF NOT EXISTS idx_freeze_events_defect
                    ON migration_freeze_defect_events(defect_id,ordinal);
            """)

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        c = durable_connect(self.db_path)
        try:
            with c:
                yield c
        finally:
            c.close()

    @staticmethod
    def _ack(value: bool) -> None:
        if type(value) is not bool or value is not True:
            raise PermissionError(ERROR + ": local operator acknowledgement required")

    @staticmethod
    def _id(value: Any, kind: str = "defect") -> str:
        pattern = PENDING_ID if kind == "pending" else DEFECT_ID
        if not isinstance(value, str) or not pattern.fullmatch(value):
            raise ValueError(ERROR + ": invalid " + kind + " id")
        return value

    @staticmethod
    def _public(record: sqlite3.Row | Mapping[str, Any]) -> dict[str, Any]:
        row = dict(record)
        return {
            "defect_id": row["defect_id"],
            "subsystem": row["subsystem"],
            "fault_kind": row["fault_kind"],
            "reproduction_claim": row["reproduction_claim"],
            "local_owner": row["local_owner"],
            "severity": row["severity"],
            "status": row["state"],
            "freeze_scope": row["freeze_scope"],
            "pending_case_id": row["pending_case_id"],
            "registered_at": row["registered_at"],
            "updated_at": row["updated_at"],
            "review_count": int(row["review_count"]),
            "blocks_migration_acceptance_recommendation": True,
            "native_migration_freeze_enforced": False,
            "fixture_reproduction_verified": False,
            "focused_regression_verified": False,
            "cross_regression_verified": False,
            "live_validation_verified": False,
            "source_project_parity_verified": False,
            "owner_approval_verified": False,
            "release_authorized": False,
            "defect_closed": False,
            "migration_freeze_cleared": False,
        }

    @staticmethod
    def _event(c: sqlite3.Connection, defect_id: str,
               kind: str, category: str, timestamp: str) -> None:
        ordinal = int(c.execute(
            "SELECT COALESCE(MAX(ordinal),0)+1 FROM migration_freeze_defect_events "
            "WHERE defect_id=?", (defect_id,),
        ).fetchone()[0])
        c.execute("""
            INSERT INTO migration_freeze_defect_events
                (event_id,defect_id,ordinal,event_kind,category,recorded_at)
            VALUES (?,?,?,?,?,?)
        """, ("mfd-event-" + uuid.uuid4().hex, defect_id,
              ordinal, kind, category, timestamp))

    def register(
        self, request: Mapping[str, Any], *,
        severity: str = "BLOCKER", operator_acknowledged: bool = False,
    ) -> dict[str, Any]:
        self._ack(operator_acknowledged)
        if not isinstance(severity, str) or severity not in SEVERITIES:
            raise ValueError(ERROR + ": invalid severity")
        route = route_local_fault(request)
        if route["manual_triage_required"]:
            raise ValueError(ERROR + ": unknown fault requires manual triage")
        if route["safety_review_required"] and severity == "REVIEW_REQUIRED":
            raise ValueError(ERROR + ": safety-sensitive fault requires blocker severity")
        defect_id, ts = "mfd-" + uuid.uuid4().hex, _now()
        with self._connect() as c:
            c.execute("BEGIN IMMEDIATE")
            c.execute("""
                INSERT INTO migration_freeze_defects (
                    defect_id,subsystem,fault_kind,reproduction_claim,local_owner,
                    severity,state,freeze_scope,registered_at,updated_at
                ) VALUES (?,?,?,?,?,?,?,?,?,?)
            """, (
                defect_id,route["subsystem"],route["fault_kind"],
                route["reproduction_claim"],route["local_owner"],severity,
                "BLOCKING_PENDING_OWNER_REVIEW","PR33_MIGRATION_ACCEPTANCE",
                ts,ts,
            ))
            self._event(c,defect_id,"REGISTERED_BLOCKER",severity,ts)
        return self.get(defect_id)

    def record_review(
        self, defect_id: str, category: str, *,
        operator_acknowledged: bool = False,
    ) -> dict[str, Any]:
        self._ack(operator_acknowledged)
        defect_id = self._id(defect_id)
        if not isinstance(category, str) or category not in REVIEWS:
            raise ValueError(ERROR + ": invalid review category")
        new_state = (
            "BLOCKING_PENDING_LIVE_VALIDATION"
            if category == "PENDING_LIVE_VALIDATION_REPORTED" else
            "BLOCKING_PENDING_OWNER_REVIEW"
            if category in {"SOURCE_GAP_REPORTED","OWNER_HOLD_REPORTED"} else
            "BLOCKING_UNDER_INVESTIGATION"
        )
        ts = _now()
        with self._connect() as c:
            c.execute("BEGIN IMMEDIATE")
            exists = c.execute(
                "SELECT 1 FROM migration_freeze_defects WHERE defect_id=?",
                (defect_id,),
            ).fetchone()
            if exists is None:
                raise KeyError("migration_freeze_defect_not_found")
            self._event(c,defect_id,"REVIEW_DECLARED_UNVERIFIED",category,ts)
            c.execute("""
                UPDATE migration_freeze_defects
                SET state=?,updated_at=?,review_count=review_count+1
                WHERE defect_id=?
            """,(new_state,ts,defect_id))
        return self.get(defect_id)

    def link_pending_case(
        self, defect_id: str, pending_case_id: str,
        pending_store: PendingLiveValidationStore, *,
        operator_acknowledged: bool = False,
    ) -> dict[str, Any]:
        """Require CAP-242 reference to exist and match fault labels.

        This is a structurally checked link only, not telemetry provenance.
        """
        self._ack(operator_acknowledged)
        defect_id = self._id(defect_id)
        pending_case_id = self._id(pending_case_id,"pending")
        if not isinstance(pending_store,PendingLiveValidationStore):
            raise ValueError(ERROR + ": trusted pending validation store required")
        candidate = pending_store.get(pending_case_id)
        ts = _now()
        with self._connect() as c:
            c.execute("BEGIN IMMEDIATE")
            prior = c.execute(
                "SELECT * FROM migration_freeze_defects WHERE defect_id=?",
                (defect_id,),
            ).fetchone()
            if prior is None:
                raise KeyError("migration_freeze_defect_not_found")
            if prior["pending_case_id"] is not None:
                raise ValueError(ERROR + ": pending case already linked")
            if (candidate["subsystem"] != prior["subsystem"] or
                    candidate["fault_kind"] != prior["fault_kind"]):
                raise ValueError(ERROR + ": pending case scope mismatch")
            self._event(c,defect_id,"PENDING_CASE_LINKED_UNVERIFIED",
                        "PENDING_VALIDATION",ts)
            c.execute("""
                UPDATE migration_freeze_defects
                SET pending_case_id=?,state=?,updated_at=?,review_count=review_count+1
                WHERE defect_id=?
            """,(pending_case_id,"BLOCKING_PENDING_LIVE_VALIDATION",ts,defect_id))
        return self.get(defect_id)

    def get(self, defect_id: str) -> dict[str, Any]:
        defect_id = self._id(defect_id)
        with self._connect() as c:
            row = c.execute(
                "SELECT * FROM migration_freeze_defects WHERE defect_id=?",
                (defect_id,),
            ).fetchone()
        if row is None:
            raise KeyError("migration_freeze_defect_not_found")
        return self._public(row)

    def history(self, defect_id: str, *, limit: int = 100) -> list[dict[str,Any]]:
        defect_id = self._id(defect_id)
        self._limit(limit)
        self.get(defect_id)
        with self._connect() as c:
            rows = c.execute("""
                SELECT ordinal,event_kind,category,recorded_at
                FROM migration_freeze_defect_events
                WHERE defect_id=? ORDER BY ordinal DESC LIMIT ?
            """,(defect_id,limit)).fetchall()
        return [dict(row) for row in rows]

    @staticmethod
    def _limit(limit: int) -> None:
        if type(limit) is not int or not 1 <= limit <= 200:
            raise ValueError(ERROR + ": invalid limit")

    def state(self, *, limit: int = 100) -> dict[str, Any]:
        self._limit(limit)
        with self._connect() as c:
            rows = c.execute("""
                SELECT * FROM migration_freeze_defects
                ORDER BY updated_at DESC,defect_id DESC LIMIT ?
            """,(limit,)).fetchall()
            total = int(c.execute(
                "SELECT COUNT(*) FROM migration_freeze_defects"
            ).fetchone()[0])
        obligations = [
            {"check": label,"status":"UNKNOWN","verified":False}
            for label in RELEASE_OBLIGATIONS
        ]
        return {
            "ok": True,"schema":SCHEMA,
            "source_capability":SOURCE_CAPABILITY,"audit_unit":AUDIT_UNIT,
            "scope":"PR33_MIGRATION_ACCEPTANCE",
            "status":("RECORDED_BLOCKERS_REQUIRE_OWNER_REVIEW"
                      if total else "NO_RECORDED_BLOCKERS_UNVERIFIED"),
            "record_count":len(rows),"total_record_count":total,
            "active_recorded_blocker_count":total,
            "items":[self._public(row) for row in rows],
            "release_obligations":obligations,
            "release_obligation_count":len(obligations),
            "bounded":True,"native_migration_freeze_enforced":False,
            "release_authorized":False,"all_defects_closed":False,
            "full_validation_passed":False,
            "owner_approval_verified":False,"github_actions_started":False,
            "write_authority":"LOCAL_EXPLICIT_OPERATOR_ACKNOWLEDGEMENT_ONLY",
            "uncertainty":(
                "This is a separately persisted migration blocker ledger. "
                "It does not enforce an external migration freeze. "
                "Reported local regression or observation results and CLI "
                "acknowledgement do not verify owner approval, source parity, "
                "independent live acceptance or defect closure."
            ),
        }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="CAP-243 freeze blocker register")
    parser.add_argument("--database",required=True)
    parser.add_argument("--pending-database")
    parser.add_argument("--operator-acknowledged",action="store_true")
    sub = parser.add_subparsers(dest="command",required=True)
    add = sub.add_parser("register")
    for key in ("subsystem","fault-kind","reproduction"):
        add.add_argument("--"+key,required=True)
    add.add_argument("--severity",choices=sorted(SEVERITIES),default="BLOCKER")
    review = sub.add_parser("review")
    review.add_argument("--defect-id",required=True)
    review.add_argument("--category",required=True)
    link = sub.add_parser("link-pending")
    link.add_argument("--defect-id",required=True)
    link.add_argument("--pending-case-id",required=True)
    show = sub.add_parser("get")
    show.add_argument("--defect-id",required=True)
    hist = sub.add_parser("history")
    hist.add_argument("--defect-id",required=True)
    hist.add_argument("--limit",type=int,default=100)
    listing = sub.add_parser("list")
    listing.add_argument("--limit",type=int,default=100)
    args = parser.parse_args(argv)
    try:
        reg = MigrationFreezeDefectRegister(args.database)
        if args.command == "register":
            result = reg.register({
                "subsystem":args.subsystem,
                "fault_kind":args.fault_kind,
                "reproduction":args.reproduction,
            },severity=args.severity,operator_acknowledged=args.operator_acknowledged)
        elif args.command == "review":
            result = reg.record_review(
                args.defect_id,args.category,
                operator_acknowledged=args.operator_acknowledged)
        elif args.command == "link-pending":
            if not args.pending_database:
                raise ValueError(ERROR + ": pending DB required")
            pending = PendingLiveValidationStore(args.pending_database)
            result = reg.link_pending_case(
                args.defect_id,args.pending_case_id,pending,
                operator_acknowledged=args.operator_acknowledged)
        elif args.command == "get":
            result = reg.get(args.defect_id)
        elif args.command == "history":
            result = reg.history(args.defect_id,limit=args.limit)
        else:
            result = reg.state(limit=args.limit)
        print(json.dumps(result,sort_keys=True))
        return 0
    except (ValueError,TypeError,KeyError,PermissionError):
        print(json.dumps({"ok":False,"schema":SCHEMA,
                          "error":"migration_freeze_defect_request_rejected"}))
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
