from __future__ import annotations

import hashlib
import json
import sqlite3
import threading
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Optional

if __package__:
    from .msc_ingest_classifier import classification_reason_fields
    from .msc_ingest_queue_metrics import active_queue_fields
    from .msc_ingest_backlog_detail import install_transition_journal
    from .msc_ingest_review_control import install_review_controls
    from .msc_ingest_block_recovery import install_block_receipts, block_inventory
    from .msc_ingest_staging import install_staging_journal
    from .msc_ingest_recovery_control import install as install_recovery_control, active_gate, check_operation_release, next_recovery_page, telemetry
    from .msc_ingest_projection_retry import (install_retry_controls, claim, begin_dispatch, acknowledge,
        cancel, dead_letter_inventory, replay_snapshot, replay_commit, owner_request, fingerprint)
else:
    from msc_ingest_classifier import classification_reason_fields
    from msc_ingest_queue_metrics import active_queue_fields
    from msc_ingest_backlog_detail import install_transition_journal
    from msc_ingest_review_control import install_review_controls
    from msc_ingest_block_recovery import install_block_receipts, block_inventory
    from msc_ingest_staging import install_staging_journal
    from msc_ingest_recovery_control import install as install_recovery_control, active_gate, check_operation_release, next_recovery_page, telemetry
    from msc_ingest_projection_retry import (install_retry_controls, claim, begin_dispatch, acknowledge,
        cancel, dead_letter_inventory, replay_snapshot, replay_commit, owner_request, fingerprint)


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class IngestStore:
    """SQLite-backed ingest index.

    The store is intentionally independent from platform/person databases.
    Ingest proposes/stages routes; downstream services remain authoritative.
    """

    def __init__(self, db_path: Path):
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_lock = threading.Lock()
        self.initialize()

    def connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path, timeout=30)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys=ON")
        conn.execute("PRAGMA busy_timeout=30000")
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("PRAGMA synchronous=FULL")
        return conn

    def initialize(self) -> None:
        with self._init_lock:
            with self.connect() as c:
                c.executescript(
                    """
                    CREATE TABLE IF NOT EXISTS jobs (
                        id TEXT PRIMARY KEY,
                        source_name TEXT NOT NULL,
                        source_path TEXT NOT NULL,
                        source_sha256 TEXT NOT NULL UNIQUE,
                        size_bytes INTEGER NOT NULL,
                        source_project TEXT,
                        status TEXT NOT NULL,
                        disposition TEXT NOT NULL,
                        summary_json TEXT NOT NULL DEFAULT '{}',
                        error TEXT,
                        created_at TEXT NOT NULL,
                        updated_at TEXT NOT NULL
                    );

                    CREATE TABLE IF NOT EXISTS artifacts (
                        id TEXT PRIMARY KEY,
                        job_id TEXT NOT NULL REFERENCES jobs(id) ON DELETE CASCADE,
                        relative_path TEXT NOT NULL,
                        sha256 TEXT NOT NULL,
                        size_bytes INTEGER NOT NULL,
                        media_type TEXT NOT NULL,
                        artifact_type TEXT NOT NULL,
                        domain TEXT NOT NULL,
                        person_ref TEXT,
                        confidence REAL NOT NULL,
                        proposed_route TEXT NOT NULL,
                        disposition TEXT NOT NULL,
                        status TEXT NOT NULL,
                        staged_path TEXT,
                        reason TEXT NOT NULL,
                        metadata_json TEXT NOT NULL DEFAULT '{}',
                        created_at TEXT NOT NULL,
                        updated_at TEXT NOT NULL,
                        UNIQUE(job_id, relative_path, sha256)
                    );

                    CREATE TABLE IF NOT EXISTS audit_events (
                        seq INTEGER PRIMARY KEY AUTOINCREMENT,
                        job_id TEXT,
                        artifact_id TEXT,
                        event_type TEXT NOT NULL,
                        detail_json TEXT NOT NULL DEFAULT '{}',
                        created_at TEXT NOT NULL
                    );

                    CREATE INDEX IF NOT EXISTS idx_jobs_status
                    ON jobs(status, updated_at DESC);

                    CREATE INDEX IF NOT EXISTS idx_artifacts_job
                    ON artifacts(job_id, created_at);

                    CREATE INDEX IF NOT EXISTS idx_artifacts_disposition
                    ON artifacts(disposition, status, created_at);

                    CREATE TABLE IF NOT EXISTS artifact_decisions (
                        seq INTEGER PRIMARY KEY AUTOINCREMENT,
                        decision_id TEXT NOT NULL UNIQUE,
                        job_id TEXT NOT NULL REFERENCES jobs(id) ON DELETE CASCADE,
                        artifact_id TEXT NOT NULL REFERENCES artifacts(id) ON DELETE CASCADE,
                        action TEXT NOT NULL,
                        route TEXT,
                        person_ref TEXT,
                        actor TEXT NOT NULL,
                        note TEXT NOT NULL DEFAULT '',
                        created_at TEXT NOT NULL
                    );

                    CREATE INDEX IF NOT EXISTS idx_artifact_decisions_artifact
                    ON artifact_decisions(artifact_id, seq DESC);

                    CREATE INDEX IF NOT EXISTS idx_artifact_decisions_job
                    ON artifact_decisions(job_id, seq DESC);

                    CREATE TABLE IF NOT EXISTS evidence_anchors (
                        anchor_id TEXT PRIMARY KEY,
                        anchor_key TEXT NOT NULL UNIQUE,
                        anchor_basis TEXT NOT NULL,
                        canonical_artifact_id TEXT NOT NULL
                            REFERENCES artifacts(id) ON DELETE CASCADE,
                        canonical_content_sha256 TEXT NOT NULL,
                        created_at TEXT NOT NULL
                    );

                    CREATE TABLE IF NOT EXISTS evidence_occurrences (
                        artifact_id TEXT PRIMARY KEY
                            REFERENCES artifacts(id) ON DELETE CASCADE,
                        anchor_id TEXT NOT NULL
                            REFERENCES evidence_anchors(anchor_id) ON DELETE CASCADE,
                        occurrence_identity TEXT NOT NULL UNIQUE,
                        content_sha256 TEXT NOT NULL,
                        credit_status TEXT NOT NULL,
                        credit_value REAL NOT NULL,
                        duplicate_of_artifact_id TEXT,
                        decision_basis TEXT NOT NULL,
                        manifest_declared_credit TEXT,
                        created_at TEXT NOT NULL
                    );

                    CREATE INDEX IF NOT EXISTS idx_evidence_occurrences_anchor
                    ON evidence_occurrences(anchor_id, created_at, artifact_id);

                    CREATE TABLE IF NOT EXISTS artifact_people (
                        artifact_id TEXT NOT NULL REFERENCES artifacts(id) ON DELETE CASCADE,
                        person_ref TEXT NOT NULL,
                        relationship_role TEXT NOT NULL,
                        confidence REAL NOT NULL,
                        source TEXT NOT NULL,
                        actor TEXT NOT NULL,
                        note TEXT NOT NULL DEFAULT '',
                        created_at TEXT NOT NULL,
                        updated_at TEXT NOT NULL,
                        PRIMARY KEY(artifact_id, person_ref, relationship_role)
                    );

                    CREATE INDEX IF NOT EXISTS idx_artifact_people_person
                    ON artifact_people(person_ref, artifact_id);

                    CREATE TABLE IF NOT EXISTS artifact_people_revisions (
                        seq INTEGER PRIMARY KEY AUTOINCREMENT,
                        revision_id TEXT NOT NULL UNIQUE,
                        artifact_id TEXT NOT NULL REFERENCES artifacts(id) ON DELETE CASCADE,
                        people_json TEXT NOT NULL,
                        actor TEXT NOT NULL,
                        note TEXT NOT NULL DEFAULT '',
                        created_at TEXT NOT NULL
                    );

                    CREATE INDEX IF NOT EXISTS idx_artifact_people_revisions_artifact
                    ON artifact_people_revisions(artifact_id, seq DESC);

                    CREATE TABLE IF NOT EXISTS artifact_workflow (
                        artifact_id TEXT PRIMARY KEY REFERENCES artifacts(id) ON DELETE CASCADE,
                        job_id TEXT NOT NULL REFERENCES jobs(id) ON DELETE CASCADE,
                        stage TEXT NOT NULL,
                        work_state TEXT NOT NULL,
                        pass_no INTEGER NOT NULL DEFAULT 1,
                        recycle_count INTEGER NOT NULL DEFAULT 0,
                        max_recycles INTEGER NOT NULL DEFAULT 3,
                        last_delta_hash TEXT,
                        no_op_count INTEGER NOT NULL DEFAULT 0,
                        blocked_reason TEXT NOT NULL DEFAULT '',
                        last_error TEXT NOT NULL DEFAULT '',
                        completed_at TEXT,
                        retired_at TEXT,
                        created_at TEXT NOT NULL,
                        updated_at TEXT NOT NULL
                    );

                    CREATE INDEX IF NOT EXISTS idx_artifact_workflow_state
                    ON artifact_workflow(work_state, updated_at DESC);

                    CREATE INDEX IF NOT EXISTS idx_artifact_workflow_job
                    ON artifact_workflow(job_id, work_state, updated_at DESC);

                    CREATE TABLE IF NOT EXISTS projection_outbox (
                        job_id TEXT PRIMARY KEY REFERENCES jobs(id) ON DELETE CASCADE,
                        generation INTEGER NOT NULL DEFAULT 1,
                        reason TEXT NOT NULL DEFAULT '',
                        status TEXT NOT NULL DEFAULT 'pending',
                        attempts INTEGER NOT NULL DEFAULT 0,
                        max_attempts INTEGER NOT NULL DEFAULT 12,
                        next_attempt_at TEXT NOT NULL,
                        last_error TEXT NOT NULL DEFAULT '',
                        created_at TEXT NOT NULL,
                        updated_at TEXT NOT NULL,
                        delivered_at TEXT
                    );

                    CREATE INDEX IF NOT EXISTS idx_projection_outbox_due
                    ON projection_outbox(status,next_attempt_at,updated_at);
                    """
                )
                outbox_columns = {
                    str(row["name"])
                    for row in c.execute(
                        "PRAGMA table_info(projection_outbox)"
                    ).fetchall()
                }
                if "generation" not in outbox_columns:
                    c.execute(
                        """
                        ALTER TABLE projection_outbox
                        ADD COLUMN generation INTEGER NOT NULL DEFAULT 1
                        """
                    )
                # Additive journal; no historical scan or inferred arrivals.
                install_transition_journal(c)
                install_review_controls(c)
                install_block_receipts(c)
                install_staging_journal(c)
                install_retry_controls(c)
                install_recovery_control(c)
                if __package__:
                    from .msc_ingest_handoff_contract import install_intent_outbox
                else:
                    from msc_ingest_handoff_contract import install_intent_outbox
                install_intent_outbox(c)
                # Historical artifact/workflow backfill is intentionally NOT
                # performed here. IngestStore is constructed during module
                # import, before the HTTP listener exists. An unbounded
                # INSERT..SELECT over a real historical corpus can therefore
                # make Docker mark a healthy process as unavailable. The API
                # starts a bounded background bootstrap after binding the
                # listening socket instead.

    def bootstrap_legacy_workflow_batch(
        self,
        *,
        limit: int = 1000,
    ) -> dict[str, Any]:
        """Backfill pre-workflow ingest state in a bounded, restart-safe batch.

        This method is safe to call repeatedly. It only inserts missing rows,
        never rewrites owner decisions, and returns enough state for a bounded
        background worker to stop deterministically.
        """
        limit = max(1, min(int(limit), 10000))
        now = utc_now()
        inserted_workflow = 0
        inserted_outbox = 0
        with self.connect() as c:
            rows = c.execute(
                """
                SELECT a.id,a.job_id,a.status,a.disposition
                FROM artifacts a
                LEFT JOIN artifact_workflow w ON w.artifact_id=a.id
                WHERE w.artifact_id IS NULL
                ORDER BY a.created_at,a.id
                LIMIT ?
                """,
                (limit,),
            ).fetchall()
            for row in rows:
                stage, work_state = self._workflow_from_artifact(
                    str(row["status"] or ""),
                    str(row["disposition"] or ""),
                )
                retired_at = (
                    now
                    if str(row["status"] or "").strip().upper()
                    in {"REJECTED", "SUPERSEDED"}
                    else None
                )
                result = c.execute(
                    """
                    INSERT OR IGNORE INTO artifact_workflow(
                        artifact_id,job_id,stage,work_state,pass_no,recycle_count,
                        max_recycles,last_delta_hash,no_op_count,blocked_reason,
                        last_error,completed_at,retired_at,created_at,updated_at
                    ) VALUES(?,?,?,?,1,0,3,NULL,0,'','',NULL,?,?,?)
                    """,
                    (
                        str(row["id"]),
                        str(row["job_id"]),
                        stage,
                        work_state,
                        retired_at,
                        now,
                        now,
                    ),
                )
                inserted_workflow += max(0, int(result.rowcount or 0))

            outbox_rows = c.execute(
                """
                SELECT DISTINCT a.job_id
                FROM artifacts a
                JOIN artifact_workflow w ON w.artifact_id=a.id
                LEFT JOIN projection_outbox p ON p.job_id=a.job_id
                WHERE p.job_id IS NULL
                  AND NOT EXISTS (SELECT 1 FROM jobs j WHERE j.id=a.job_id AND j.status IN ('FAILED','PROCESSING'))
                  AND w.work_state='active'
                  AND (
                    a.status='APPROVED'
                    OR (
                        a.status='STAGED'
                        AND a.disposition='AUTO_STAGE'
                    )
                  )
                ORDER BY a.job_id
                LIMIT ?
                """,
                (limit,),
            ).fetchall()
            for row in outbox_rows:
                result = c.execute(
                    """
                    INSERT OR IGNORE INTO projection_outbox(
                        job_id,generation,reason,status,attempts,max_attempts,
                        next_attempt_at,last_error,created_at,updated_at,delivered_at
                    ) VALUES(?,1,'background migration: project existing ingest work',
                             'pending',0,12,?,'',?,?,NULL)
                    """,
                    (str(row["job_id"]), now, now, now),
                )
                inserted_outbox += max(0, int(result.rowcount or 0))

        workflow_more = len(rows) >= limit
        outbox_more = len(outbox_rows) >= limit
        return {
            "inserted_workflow": inserted_workflow,
            "inserted_outbox": inserted_outbox,
            "workflow_more": workflow_more,
            "outbox_more": outbox_more,
            "complete": not workflow_more and not outbox_more,
        }

    @staticmethod
    def _row(row: Optional[sqlite3.Row]) -> Optional[dict[str, Any]]:
        if row is None:
            return None
        result = dict(row)
        for key in ("summary_json", "metadata_json", "detail_json"):
            if key in result:
                raw = result.pop(key)
                try:
                    result[key.removesuffix("_json")] = json.loads(raw or "{}")
                except json.JSONDecodeError:
                    result[key.removesuffix("_json")] = {"_raw": raw}
        if {"relative_path", "reason", "disposition", "artifact_type"} <= result.keys():
            result.update(classification_reason_fields(
                result.get("metadata"), result["reason"], result["disposition"]
            ))
        return result

    @staticmethod
    def _workflow_from_artifact(status: str, disposition: str) -> tuple[str, str]:
        status = str(status or "").strip().upper()
        disposition = str(disposition or "").strip().upper()
        if status in {"REJECTED", "SUPERSEDED"}:
            return "retired", "retired"
        if status == "APPROVED":
            return "ready_for_projection", "active"
        if status == "STAGED" and disposition == "QUARANTINE":
            return "blocked", "blocked"
        if status == "STAGED" and disposition == "REVIEW_REQUIRED":
            return "owner_review", "review"
        return "staged", "active"

    @staticmethod
    def _delta_hash(value: Any) -> str:
        encoded = json.dumps(
            value,
            sort_keys=True,
            ensure_ascii=False,
            default=str,
            separators=(",", ":"),
        ).encode("utf-8")
        return hashlib.sha256(encoded).hexdigest()

    def artifact_recycle_signature(self, artifact_id: str) -> str:
        artifact_id = str(artifact_id or "").strip()
        if not artifact_id:
            raise ValueError("artifact_id is required")
        with self.connect() as c:
            row = c.execute(
                """
                SELECT sha256,proposed_route,person_ref,metadata_json
                FROM artifacts
                WHERE id=?
                """,
                (artifact_id,),
            ).fetchone()
            if row is None:
                raise KeyError(artifact_id)
            latest_decision = None
            decision_table = c.execute(
                """
                SELECT 1 FROM sqlite_master
                WHERE type='table' AND name='artifact_decisions'
                """
            ).fetchone()
            if decision_table is not None:
                decision = c.execute(
                    """
                    SELECT action,route,person_ref
                    FROM artifact_decisions
                    WHERE artifact_id=?
                    ORDER BY seq DESC
                    LIMIT 1
                    """,
                    (artifact_id,),
                ).fetchone()
                if decision is not None:
                    latest_decision = dict(decision)
        try:
            metadata = json.loads(row["metadata_json"] or "{}")
        except json.JSONDecodeError:
            metadata = {}
        if not isinstance(metadata, dict):
            metadata = {}
        people = [
            {
                "person_ref": str(item.get("person_ref") or "").strip(),
                "relationship_role": str(
                    item.get("relationship_role") or ""
                ).strip(),
                "confidence": float(item.get("confidence") or 0.0),
                "source": str(item.get("source") or "").strip(),
            }
            for item in self.artifact_people(artifact_id)
        ]
        people.sort(
            key=lambda item: (
                item["person_ref"],
                item["relationship_role"],
                item["source"],
                item["confidence"],
            )
        )
        return self._delta_hash(
            {
                "sha256": row["sha256"],
                "classification_route": row["proposed_route"],
                "classification_person_ref": row["person_ref"],
                "latest_decision": latest_decision,
                "people": people,
                "content_analysis": metadata.get("content_analysis") or {},
            }
        )

    def workflow_for_artifact(self, artifact_id: str) -> Optional[dict[str, Any]]:
        artifact_id = str(artifact_id or "").strip()
        if not artifact_id:
            return None
        with self.connect() as c:
            row = c.execute(
                "SELECT * FROM artifact_workflow WHERE artifact_id=?",
                (artifact_id,),
            ).fetchone()
        return dict(row) if row is not None else None

    def reconcile_artifact_workflow(self, artifact_id: str) -> Optional[dict[str, Any]]:
        artifact_id = str(artifact_id or "").strip()
        if not artifact_id:
            return None
        now = utc_now()
        with self.connect() as c:
            artifact = c.execute(
                "SELECT id,job_id,status,disposition FROM artifacts WHERE id=?",
                (artifact_id,),
            ).fetchone()
            if artifact is None:
                return None
            current = c.execute(
                "SELECT * FROM artifact_workflow WHERE artifact_id=?",
                (artifact_id,),
            ).fetchone()
            stage, work_state = self._workflow_from_artifact(
                artifact["status"],
                artifact["disposition"],
            )
            artifact_status = str(artifact["status"] or "").upper()
            operator_hold=c.execute("SELECT reason FROM ingest_operator_hold WHERE artifact_id=?",(artifact_id,)).fetchone()
            if operator_hold and artifact_status not in {"REJECTED","SUPERSEDED"} and current is not None:
                c.execute("""UPDATE artifact_workflow SET stage='operator_recovery_hold',work_state='blocked',
                    blocked_reason='operator_hold',last_error='',completed_at=NULL,retired_at=NULL WHERE artifact_id=?""",(artifact_id,))
                return dict(c.execute("SELECT * FROM artifact_workflow WHERE artifact_id=?",(artifact_id,)).fetchone())
            hold = c.execute("SELECT code FROM ingest_source_integrity_hold WHERE artifact_id=?",(artifact_id,)).fetchone()
            if hold and artifact_status not in {"REJECTED","SUPERSEDED"} and current is not None:
                c.execute("""UPDATE artifact_workflow SET stage='source_integrity_blocked',work_state='blocked',
                    blocked_reason=?,last_error=?,completed_at=NULL,retired_at=NULL
                    WHERE artifact_id=?""",(hold[0],hold[0],artifact_id))
                return dict(c.execute("SELECT * FROM artifact_workflow WHERE artifact_id=?",(artifact_id,)).fetchone())
            artifact_disposition = str(
                artifact["disposition"] or ""
            ).upper()
            operationally_projectable = (
                artifact_status == "APPROVED"
                or (
                    artifact_status == "STAGED"
                    and artifact_disposition == "AUTO_STAGE"
                )
            )
            if (
                current is not None
                and str(current["work_state"] or "") in {"completed", "dead_letter", "blocked"}
                and operationally_projectable
            ):
                # Verified work and safety-stopped work are terminal operational
                # states until an explicit new delta/retry action reopens them.
                return dict(current)
            retired_at = now if work_state == "retired" else None
            if current is None:
                c.execute(
                    """
                    INSERT INTO artifact_workflow(
                        artifact_id,job_id,stage,work_state,pass_no,recycle_count,
                        max_recycles,last_delta_hash,no_op_count,blocked_reason,
                        last_error,completed_at,retired_at,created_at,updated_at
                    ) VALUES(?,?,?,?,1,0,3,NULL,0,'','',NULL,?,?,?)
                    """,
                    (
                        artifact_id,
                        artifact["job_id"],
                        stage,
                        work_state,
                        retired_at,
                        now,
                        now,
                    ),
                )
            else:
                c.execute(
                    """
                    UPDATE artifact_workflow
                    SET job_id=?,stage=?,work_state=?,blocked_reason='',
                        last_error='',completed_at=NULL,retired_at=?,updated_at=?
                    WHERE artifact_id=?
                    """,
                    (
                        artifact["job_id"],
                        stage,
                        work_state,
                        retired_at,
                        now,
                        artifact_id,
                    ),
                )
            row = c.execute(
                "SELECT * FROM artifact_workflow WHERE artifact_id=?",
                (artifact_id,),
            ).fetchone()
        return dict(row) if row is not None else None

    def transition_artifact_workflow(
        self,
        artifact_id: str,
        *,
        stage: str,
        work_state: str,
        reason: str = "",
        error: str = "",
        delta_hash: str | None = None,
    ) -> dict[str, Any]:
        artifact_id = str(artifact_id or "").strip()
        stage = str(stage or "").strip().lower()
        work_state = str(work_state or "").strip().lower()
        if work_state not in {
            "active", "review", "blocked", "completed", "retired", "dead_letter"
        }:
            raise ValueError("unsupported ingest workflow state")
        if not artifact_id or not stage:
            raise ValueError("artifact_id and stage are required")
        current = self.workflow_for_artifact(artifact_id)
        if current is None:
            current = self.reconcile_artifact_workflow(artifact_id)
        if current is None:
            raise KeyError(artifact_id)

        now = utc_now()
        completed_at = now if work_state == "completed" else None
        retired_at = now if work_state == "retired" else None
        ignored = False
        with self.connect() as c:
            # Serialize the terminal-state check with the transition itself.
            # A stale Master callback must never reopen work after ingest has
            # safety-stopped or retired the artifact.
            c.execute("BEGIN IMMEDIATE")
            row = c.execute(
                "SELECT * FROM artifact_workflow WHERE artifact_id=?",
                (artifact_id,),
            ).fetchone()
            if row is None:
                raise KeyError(artifact_id)
            current = dict(row)
            current_state = str(current.get("work_state") or "")
            if (
                (current_state in {"dead_letter", "retired"} and work_state != current_state)
                or (work_state in {"active","completed"} and not active_gate(c,artifact_id)
                    and current_state in {"blocked","review","dead_letter","retired"})
                or (current_state=="blocked" and work_state in {"active","completed"})
            ):
                result = dict(current)
                result["transition_ignored"] = True
                result["ignored_reason"] = "terminal_workflow_state"
                ignored = True
            else:
                c.execute(
                    """
                    UPDATE artifact_workflow
                    SET stage=?,work_state=?,blocked_reason=?,last_error=?,
                        last_delta_hash=COALESCE(?,last_delta_hash),
                        completed_at=?,retired_at=?,updated_at=?
                    WHERE artifact_id=?
                    """,
                    (
                        stage,
                        work_state,
                        str(reason or "")[:4000]
                        if work_state in {"blocked", "dead_letter"}
                        else "",
                        str(error or "")[:4000],
                        str(delta_hash or "").strip() or None,
                        completed_at,
                        retired_at,
                        now,
                        artifact_id,
                    ),
                )
                row = c.execute(
                    "SELECT * FROM artifact_workflow WHERE artifact_id=?",
                    (artifact_id,),
                ).fetchone()
                result = dict(row)

        if ignored:
            self.event(
                job_id=current.get("job_id"),
                artifact_id=artifact_id,
                event_type="ARTIFACT_WORKFLOW_TRANSITION_IGNORED",
                detail={
                    "requested_stage": stage,
                    "requested_work_state": work_state,
                    "current_stage": current.get("stage"),
                    "current_work_state": current.get("work_state"),
                    "reason": "terminal workflow state requires an explicit recovery path",
                },
            )
            return result

        self.event(
            job_id=current.get("job_id"),
            artifact_id=artifact_id,
            event_type="ARTIFACT_WORKFLOW_TRANSITION",
            detail={
                "stage": stage,
                "work_state": work_state,
                "reason": str(reason or "")[:4000],
                "error": str(error or "")[:4000],
                "delta_hash": str(delta_hash or "") or None,
            },
        )
        return result

    def request_artifact_recycle(
        self,
        artifact_id: str,
        *,
        reason: str,
        delta_hash: str | None = None,
        max_recycles: int | None = None,
    ) -> dict[str, Any]:
        artifact_id = str(artifact_id or "").strip()
        if not artifact_id:
            raise ValueError("artifact_id is required")
        current = self.workflow_for_artifact(artifact_id)
        if current is None:
            current = self.reconcile_artifact_workflow(artifact_id)
        if current is None:
            raise KeyError(artifact_id)

        normalized_delta = str(delta_hash or "").strip() or None
        now = utc_now()
        outcome = ""
        with self.connect() as c:
            # Serialize recycle decisions so two concurrent requests cannot
            # both consume the same final safety-bound slot.
            c.execute("BEGIN IMMEDIATE")
            row = c.execute(
                "SELECT * FROM artifact_workflow WHERE artifact_id=?",
                (artifact_id,),
            ).fetchone()
            if row is None:
                raise KeyError(artifact_id)
            current = dict(row)
            gate = c.execute("SELECT a.status,a.disposition,j.status FROM artifacts a JOIN jobs j ON j.id=a.job_id WHERE a.id=?",(artifact_id,)).fetchone()
            if gate is None or gate[0] in {"REJECTED","SUPERSEDED"} or gate[1] in {"QUARANTINE","REVIEW_REQUIRED"} or gate[2] in {"FAILED","PROCESSING"} or c.execute("SELECT 1 FROM ingest_operator_hold WHERE artifact_id=?",(artifact_id,)).fetchone():
                raise ValueError("owner-held or failed source requires explicit recovery before recycle")
            if str(current.get("work_state") or "") == "retired":
                raise ValueError("retired artifacts cannot be recycled")

            requested_max = (
                int(max_recycles)
                if max_recycles is not None
                else int(current.get("max_recycles") or 3)
            )
            requested_max = max(1, min(requested_max, 20))
            prior_delta = (
                str(current.get("last_delta_hash") or "").strip() or None
            )

            if normalized_delta and prior_delta == normalized_delta:
                c.execute(
                    """
                    UPDATE artifact_workflow
                    SET no_op_count=no_op_count+1,max_recycles=?,updated_at=?
                    WHERE artifact_id=?
                    """,
                    (requested_max, now, artifact_id),
                )
                outcome = "no_new_delta"
            elif int(current.get("recycle_count") or 0) >= requested_max:
                c.execute(
                    """
                    UPDATE artifact_workflow
                    SET stage='recycle_limit_reached',
                        work_state='dead_letter',
                        max_recycles=?,
                        last_delta_hash=COALESCE(?,last_delta_hash),
                        blocked_reason='recycle safety bound reached',
                        last_error=?,
                        completed_at=NULL,
                        retired_at=NULL,
                        updated_at=?
                    WHERE artifact_id=?
                    """,
                    (
                        requested_max,
                        normalized_delta,
                        str(reason or "")[:4000],
                        now,
                        artifact_id,
                    ),
                )
                outcome = "recycle_limit_reached"
            else:
                c.execute(
                    """
                    UPDATE artifact_workflow
                    SET stage='recycle_pending',work_state='active',
                        pass_no=pass_no+1,
                        recycle_count=recycle_count+1,
                        max_recycles=?,last_delta_hash=?,no_op_count=0,
                        blocked_reason='',last_error='',completed_at=NULL,
                        retired_at=NULL,updated_at=?
                    WHERE artifact_id=?
                    """,
                    (
                        requested_max,
                        normalized_delta,
                        now,
                        artifact_id,
                    ),
                )
                outcome = "new_delta"

            row = c.execute(
                "SELECT * FROM artifact_workflow WHERE artifact_id=?",
                (artifact_id,),
            ).fetchone()
            result = dict(row)

        if outcome == "no_new_delta":
            self.event(
                job_id=result.get("job_id"),
                artifact_id=artifact_id,
                event_type="ARTIFACT_RECYCLE_NOOP",
                detail={
                    "reason": str(reason or "")[:4000],
                    "delta_hash": normalized_delta,
                    "stopped": True,
                    "looplock_prevented": True,
                },
            )
            result["recycle_started"] = False
            result["recycle_reason"] = outcome
            return result

        if outcome == "recycle_limit_reached":
            self.event(
                job_id=result.get("job_id"),
                artifact_id=artifact_id,
                event_type="ARTIFACT_WORKFLOW_TRANSITION",
                detail={
                    "stage": "recycle_limit_reached",
                    "work_state": "dead_letter",
                    "reason": "recycle safety bound reached",
                    "error": str(reason or "")[:4000],
                    "delta_hash": normalized_delta,
                    "looplock_prevented": True,
                },
            )
            result["recycle_started"] = False
            result["recycle_reason"] = outcome
            return result

        self.event(
            job_id=result.get("job_id"),
            artifact_id=artifact_id,
            event_type="ARTIFACT_RECYCLE_STARTED",
            detail={
                "reason": str(reason or "")[:4000],
                "delta_hash": normalized_delta,
                "recycle_count": int(result["recycle_count"]),
                "max_recycles": int(result["max_recycles"]),
                "pass_no": int(result["pass_no"]),
            },
        )
        result["recycle_started"] = True
        result["recycle_reason"] = outcome
        return result

    def hold_source_integrity(self, artifact_id, *, expected_sha256, code, expected_staged_path=None):
        """Revoke automatic eligibility; retain original approval/receipt history."""
        now=utc_now()
        allowed={"staged_file_missing","staged_file_unreadable","staged_file_unavailable",
                 "source_checksum_mismatch","source_size_mismatch","source_changed_during_read","unsafe_staged_path","invalid_expected_checksum"}
        code=code if code in allowed else "source_integrity_failed"
        with self.connect() as c:
            c.execute("BEGIN IMMEDIATE")
            row=c.execute("SELECT id,job_id,status,sha256,staged_path FROM artifacts WHERE id=?",(artifact_id,)).fetchone()
            if row is None or row["sha256"]!=expected_sha256 or row["status"] in {"REJECTED","SUPERSEDED"}:
                return False
            if expected_staged_path is not None and row["staged_path"]!=expected_staged_path:
                return False
            c.execute("""INSERT INTO ingest_source_integrity_hold VALUES(?,?,?,?)
                ON CONFLICT(artifact_id) DO UPDATE SET code=excluded.code""",
                (artifact_id,code,expected_sha256,now))
            c.execute("UPDATE artifacts SET status='STAGED',disposition='QUARANTINE',updated_at=? WHERE id=?",(now,artifact_id))
            c.execute("""UPDATE artifact_workflow SET stage='source_integrity_blocked',work_state='blocked',
                blocked_reason=?,last_error=?,updated_at=?,completed_at=NULL,retired_at=NULL WHERE artifact_id=?""",(code,code,now,artifact_id))
            c.execute("INSERT INTO audit_events(job_id,artifact_id,event_type,detail_json,created_at) VALUES(?,?,?,?,?)",
                (row["job_id"],artifact_id,"ARTIFACT_SOURCE_INTEGRITY_BLOCKED",json.dumps({"schema":"MSC-INGEST-SOURCE-INTEGRITY-1.0","code":code,"owner_recovery_required":True}),now))
        return True

    def record_encoding_recovery(self,artifact_id,job_id,expected_revision,analysis,sha256,staged_path):
        if __package__:
            from .msc_ingest_review_control import check_revision, revision_for
        else:
            from msc_ingest_review_control import check_revision, revision_for
        with self.connect() as c:
            c.execute("BEGIN IMMEDIATE")
            row=c.execute("SELECT * FROM artifacts WHERE id=? AND job_id=?",(artifact_id,job_id)).fetchone()
            if not row or row["status"]!="STAGED" or row["disposition"] not in {"QUARANTINE","REVIEW_REQUIRED"} or row["sha256"]!=sha256 or row["staged_path"]!=staged_path:
                raise ValueError("source_or_review_changed")
            check_revision(expected_revision,revision_for(c,artifact_id))
            metadata=json.loads(row["metadata_json"] or "{}")
            if metadata.get("content_analysis",{}).get("status")!="decode_failed":
                raise ValueError("decode_failure_required")
            # Candidate-only separate recovery receipt; preserve original analysis/classification.
            metadata["encoding_recovery"]={"schema":"MSC-INGEST-ENCODING-RECOVERY-1.0","analysis":analysis,"owner_selected":True,"approval_granted":False}
            c.execute("UPDATE artifacts SET metadata_json=?,updated_at=? WHERE id=?",(json.dumps(metadata,sort_keys=True),utc_now(),artifact_id))
            c.execute("INSERT INTO audit_events(job_id,artifact_id,event_type,detail_json,created_at) VALUES(?,?,?,?,?)",
                (job_id,artifact_id,"ARTIFACT_ENCODING_RECOVERY",json.dumps({"status":analysis.get("status"),"approval_granted":False}),utc_now()))

    def recovery_page(self,*,limit=20):
        with self.connect() as c:
            c.execute("BEGIN IMMEDIATE")
            return next_recovery_page(c,limit=limit)

    def recovery_telemetry(self,job_id):
        with self.connect() as c:
            c.execute("BEGIN")
            return telemetry(c,job_id)

    def recovery_transition(self,job_id,artifact_id,*,action,expected_revision,operation_key,verified_sha=None,verified_path=None):
        if __package__:
            from .msc_ingest_review_control import check_revision,revision_for,validate_request_key,request_fingerprint
        else:
            from msc_ingest_review_control import check_revision,revision_for,validate_request_key,request_fingerprint
        if action not in {"hold","release"}:
            raise ValueError("invalid_recovery_transition")
        validate_request_key(operation_key)
        fp=request_fingerprint({"action":action,"job_id":job_id,"artifact_id":artifact_id,"revision":expected_revision})
        now=utc_now()
        with self.connect() as c:
            c.execute("BEGIN IMMEDIATE")
            row=c.execute("SELECT * FROM artifacts WHERE id=? AND job_id=?",(artifact_id,job_id)).fetchone()
            if row is None:
                raise KeyError("artifact_not_found")
            prior=c.execute("SELECT payload_sha256,result_json FROM ingest_review_request WHERE artifact_id=? AND request_key=?",(artifact_id,operation_key)).fetchone()
            if prior:
                if prior[0]!=fp:
                    raise ValueError("idempotency_key_conflict")
                return {**json.loads(prior[1]),"idempotent_replay":True}
            check_revision(expected_revision,revision_for(c,artifact_id))
            if row["status"] in {"REJECTED","SUPERSEDED"}:
                raise ValueError("terminal_artifact")
            workflow=c.execute("SELECT * FROM artifact_workflow WHERE artifact_id=?",(artifact_id,)).fetchone()
            if not workflow or workflow["work_state"] in {"retired","completed"}:
                raise ValueError("not_recoverable_workflow")
            if action=="hold":
                c.execute("INSERT OR IGNORE INTO ingest_operator_hold VALUES(?, 'owner_hold',?)",(artifact_id,now))
                c.execute("UPDATE artifacts SET updated_at=? WHERE id=?",(now,artifact_id))
                c.execute("""UPDATE artifact_workflow SET stage='operator_recovery_hold',work_state='blocked',
                    blocked_reason='operator_hold',updated_at=? WHERE artifact_id=?""",(now,artifact_id))
                state="blocked"
            else:
                if verified_sha!=row["sha256"] or verified_path!=row["staged_path"]:
                    raise ValueError("verified_source_changed")
                parent=c.execute("SELECT status FROM jobs WHERE id=?",(job_id,)).fetchone()
                if not parent or parent[0] in {"FAILED","PROCESSING","REJECTED","SUPERSEDED"}:
                    raise ValueError("source_not_ready")
                integrity=c.execute("SELECT 1 FROM ingest_source_integrity_hold WHERE artifact_id=?",(artifact_id,)).fetchone()
                held=c.execute("SELECT 1 FROM ingest_operator_hold WHERE artifact_id=?",(artifact_id,)).fetchone()
                if integrity:
                    c.execute("DELETE FROM ingest_source_integrity_hold WHERE artifact_id=?",(artifact_id,))
                    c.execute("DELETE FROM ingest_operator_hold WHERE artifact_id=?",(artifact_id,))
                    c.execute("UPDATE artifacts SET status='STAGED',disposition='REVIEW_REQUIRED',updated_at=? WHERE id=?",(now,artifact_id))
                    stage,state="owner_review","review"
                elif held and row["status"]=="STAGED" and row["disposition"] in {"REVIEW_REQUIRED","QUARANTINE"}:
                    c.execute("DELETE FROM ingest_operator_hold WHERE artifact_id=?",(artifact_id,))
                    c.execute("UPDATE artifacts SET updated_at=? WHERE id=?",(now,artifact_id))
                    stage,state=self._workflow_from_artifact(row["status"],row["disposition"])
                else:
                    if row["status"]!="APPROVED" or row["disposition"]!="APPROVED_FOR_DOWNSTREAM_IMPORT" or workflow["work_state"] not in {"blocked","dead_letter"}:
                        raise ValueError("blocked_approved_operation_required")
                    check_operation_release(c,artifact_id)
                    c.execute("DELETE FROM ingest_operator_hold WHERE artifact_id=?",(artifact_id,))
                    c.execute("UPDATE artifacts SET updated_at=? WHERE id=?",(now,artifact_id))
                    if not active_gate(c,artifact_id):
                        raise ValueError("approval_gate_not_satisfied")
                    stage,state="ready_for_projection","active"
                c.execute("""UPDATE artifact_workflow SET stage=?,work_state=?,blocked_reason='',last_error='',
                    completed_at=NULL,retired_at=NULL,updated_at=? WHERE artifact_id=?""",(stage,state,now,artifact_id))
            result={"schema":"MSC-INGEST-RECOVERY-CONTROL-1.0","job_id":job_id,"artifact_id":artifact_id,
                "action":action,"work_state":state,"review_revision":revision_for(c,artifact_id),
                "approval_granted":False,"idempotent_replay":False,
                "already_dispatched_operation_may_complete":action=="hold"}
            c.execute("INSERT INTO ingest_review_request VALUES(?,?,?,?)",(artifact_id,operation_key,fp,json.dumps(result,sort_keys=True)))
            c.execute("INSERT INTO audit_events(job_id,artifact_id,event_type,detail_json,created_at) VALUES(?,?,?,?,?)",
                (job_id,artifact_id,"ARTIFACT_RECOVERY_"+action.upper(),json.dumps(result,sort_keys=True),now))
            return result

    def blocked_inventory(self, job_id, *, limit=100, after_id="", overdue_seconds=86400):
        with self.connect() as c:
            c.execute("BEGIN")
            return block_inventory(c,job_id,limit=limit,after_id=after_id,overdue_seconds=overdue_seconds)

    def workflow_inventory(
        self,
        *,
        include_history: bool = False,
        limit: int = 100,
        offset: int = 0,
    ) -> dict[str, Any]:
        limit = max(1, min(int(limit), 500))
        offset = max(0, int(offset))
        where = (
            "WHERE w.work_state IN ('completed','retired')"
            if include_history
            else "WHERE w.work_state NOT IN ('completed','retired')"
        )
        with self.connect() as c:
            total = int(
                c.execute(
                    "SELECT COUNT(*) FROM artifact_workflow w " + where
                ).fetchone()[0]
            )
            handoff_fields="NULL AS adapter_handoff_state,NULL AS adapter_handoff_reason"
            handoff_joins=""
            if c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='ingest_delivery_operation'").fetchone():
                handoff_fields="COALESCE(o.state,i.state) AS adapter_handoff_state,o.reason_code AS adapter_handoff_reason"
                handoff_joins="""LEFT JOIN ingest_handoff_intent i ON i.decision_id=(SELECT decision_id FROM artifact_decisions WHERE artifact_id=a.id ORDER BY seq DESC LIMIT 1)
                    LEFT JOIN ingest_delivery_operation o ON o.artifact_id=a.id AND o.decision_id=(SELECT decision_id FROM artifact_decisions WHERE artifact_id=a.id ORDER BY seq DESC LIMIT 1)"""
                if c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='ingest_handoff_cancel'").fetchone():
                    handoff_fields="CASE WHEN x.decision_id IS NOT NULL AND COALESCE(o.state,'')<>'delivered' THEN 'cancelled' ELSE COALESCE(o.state,i.state) END AS adapter_handoff_state,o.reason_code AS adapter_handoff_reason"
                    handoff_joins+=" LEFT JOIN ingest_handoff_cancel x ON x.decision_id=(SELECT decision_id FROM artifact_decisions WHERE artifact_id=a.id ORDER BY seq DESC LIMIT 1)"
            rows = c.execute(
                """
                SELECT
                    w.*,
                    a.relative_path,a.domain,a.artifact_type,a.status AS artifact_status,
                    a.disposition,a.person_ref,a.confidence,a.proposed_route,
                    j.source_name,j.source_project,
                    p.status AS projection_handoff_status,
                    p.attempts AS projection_handoff_attempts,
                    p.max_attempts AS projection_handoff_max_attempts,
                    p.last_error AS projection_handoff_error,
                    p.next_attempt_at AS projection_handoff_next_attempt_at,
                """ + handoff_fields + """
                FROM artifact_workflow w
                JOIN artifacts a ON a.id=w.artifact_id
                JOIN jobs j ON j.id=w.job_id
                LEFT JOIN projection_outbox p ON p.job_id=w.job_id
                """ + handoff_joins + " "
                + where
                + """
                ORDER BY
                    CASE w.work_state
                        WHEN 'dead_letter' THEN 0
                        WHEN 'blocked' THEN 1
                        WHEN 'review' THEN 2
                        ELSE 3
                    END,
                    w.updated_at DESC,w.artifact_id
                LIMIT ? OFFSET ?
                """,
                (limit, offset),
            ).fetchall()
        items = [dict(row) for row in rows]
        next_offset = offset + len(items)
        return {
            "total": total,
            "offset": offset,
            "limit": limit,
            "items": items,
            "next_offset": next_offset if next_offset < total else None,
            "complete": next_offset >= total,
            "include_history": bool(include_history),
        }

    def workflow_job_inventory(
        self,
        *,
        include_history: bool = False,
        limit: int = 100,
        offset: int = 0,
    ) -> dict[str, Any]:
        """Return workflow work aggregated by job instead of artifact page."""
        limit = max(1, min(int(limit), 500))
        offset = max(0, int(offset))
        where = (
            "WHERE w.work_state IN ('completed','retired')"
            if include_history
            else "WHERE w.work_state NOT IN ('completed','retired')"
        )
        with self.connect() as c:
            total = int(
                c.execute(
                    "SELECT COUNT(DISTINCT w.job_id) FROM artifact_workflow w "
                    + where
                ).fetchone()[0]
            )
            rows = c.execute(
                """
                SELECT
                    w.job_id AS id,
                    j.source_name,
                    j.source_project,
                    j.status AS job_status,
                    j.disposition AS job_disposition,
                    COUNT(*) AS active_artifact_count,
                    (
                        SELECT COUNT(*)
                        FROM artifacts all_artifacts
                        WHERE all_artifacts.job_id=w.job_id
                    ) AS artifact_count,
                    SUM(CASE WHEN w.work_state='active' THEN 1 ELSE 0 END)
                        AS workflow_active,
                    SUM(CASE WHEN w.work_state='review' THEN 1 ELSE 0 END)
                        AS workflow_review,
                    SUM(CASE WHEN w.work_state='blocked' THEN 1 ELSE 0 END)
                        AS workflow_blocked,
                    SUM(CASE WHEN w.work_state='dead_letter' THEN 1 ELSE 0 END)
                        AS workflow_dead_letter,
                    SUM(CASE WHEN w.work_state='completed' THEN 1 ELSE 0 END)
                        AS workflow_completed,
                    SUM(CASE WHEN w.work_state='retired' THEN 1 ELSE 0 END)
                        AS workflow_retired,
                    MAX(w.updated_at) AS workflow_updated_at,
                    MAX(
                        CASE w.work_state
                            WHEN 'dead_letter' THEN 4
                            WHEN 'blocked' THEN 3
                            WHEN 'review' THEN 2
                            WHEN 'active' THEN 1
                            ELSE 0
                        END
                    ) AS workflow_priority
                FROM artifact_workflow w
                JOIN jobs j ON j.id=w.job_id
                """
                + where
                + """
                GROUP BY
                    w.job_id,j.source_name,j.source_project,
                    j.status,j.disposition
                ORDER BY workflow_priority DESC,workflow_updated_at DESC,w.job_id
                LIMIT ? OFFSET ?
                """,
                (limit, offset),
            ).fetchall()
        jobs = []
        for row in rows:
            raw = dict(row)
            states = {
                state: int(raw.get("workflow_" + state) or 0)
                for state in (
                    "active", "review", "blocked", "dead_letter",
                    "completed", "retired",
                )
                if int(raw.get("workflow_" + state) or 0) > 0
            }
            if include_history:
                display_status = str(raw["job_status"] or "")
                display_disposition = str(raw["job_disposition"] or "")
            elif states.get("dead_letter"):
                display_status = "STOPPED"
                display_disposition = "DEAD_LETTER"
            elif states.get("blocked"):
                display_status = "BLOCKED"
                display_disposition = "BLOCKED"
            elif states.get("review") and not states.get("active"):
                display_status = "NEEDS REVIEW"
                display_disposition = "REVIEW_REQUIRED"
            elif states.get("review"):
                display_status = "WORKING + REVIEW"
                display_disposition = "REVIEW_REQUIRED"
            else:
                display_status = "WORKING"
                display_disposition = "ACTIVE_WORK"
            jobs.append(
                {
                    "id": raw["id"],
                    "source_name": raw["source_name"],
                    "source_project": raw["source_project"],
                    "status": display_status,
                    "disposition": display_disposition,
                    "job_status": raw["job_status"],
                    "job_disposition": raw["job_disposition"],
                    "artifact_count": int(raw["artifact_count"] or 0),
                    "active_artifact_count": int(
                        raw["active_artifact_count"] or 0
                    ),
                    "workflow_updated_at": raw["workflow_updated_at"],
                    "summary": {
                        "artifact_count": int(raw["artifact_count"] or 0),
                        "active_artifact_count": int(
                            raw["active_artifact_count"] or 0
                        ),
                        "workflow_states": states,
                    },
                }
            )
        next_offset = offset + len(jobs)
        return {
            "total": total,
            "offset": offset,
            "limit": limit,
            "jobs": jobs,
            "next_offset": next_offset if next_offset < total else None,
            "complete": next_offset >= total,
            "include_history": bool(include_history),
        }

    def workflow_counts(self) -> dict[str, int]:
        with self.connect() as c:
            rows = c.execute(
                "SELECT work_state,COUNT(*) AS n FROM artifact_workflow GROUP BY work_state"
            ).fetchall()
            active_jobs = int(
                c.execute(
                    """
                    SELECT COUNT(DISTINCT job_id)
                    FROM artifact_workflow
                    WHERE work_state NOT IN ('completed','retired')
                    """
                ).fetchone()[0]
            )
        counts = {str(row["work_state"]): int(row["n"]) for row in rows}
        active_work = sum(
            counts.get(state, 0)
            for state in ("active", "review", "blocked", "dead_letter")
        )
        return {
            "work_total": sum(counts.values()),
            "work_active_queue": active_work,
            "jobs_active_work": active_jobs,
            **{f"work_{state}": count for state, count in counts.items()},
        }

    @staticmethod
    def _normalize_people(people: list[dict[str, Any]]) -> list[dict[str, Any]]:
        allowed_roles = {
            "subject", "participant", "sender", "recipient", "mentioned",
            "depicted", "author", "related", "uploader",
        }
        normalized: list[dict[str, Any]] = []
        seen: set[tuple[str, str]] = set()
        for raw in people:
            if not isinstance(raw, dict):
                raise ValueError("each artifact person relationship must be an object")
            person_ref = str(raw.get("person_ref") or "").strip()
            role = str(raw.get("relationship_role") or raw.get("role") or "related").strip().lower()
            if not person_ref or len(person_ref) > 128 or any(ch in person_ref for ch in ("/", "\\", "\x00")):
                raise ValueError("invalid person_ref")
            if role not in allowed_roles:
                raise ValueError(f"unsupported artifact person role: {role}")
            confidence = float(raw.get("confidence", 1.0))
            if confidence < 0 or confidence > 1:
                raise ValueError("artifact person confidence must be between 0 and 1")
            source = str(raw.get("source") or "owner_review").strip()[:128] or "owner_review"
            key = (person_ref, role)
            if key in seen:
                continue
            seen.add(key)
            normalized.append({
                "person_ref": person_ref,
                "relationship_role": role,
                "confidence": confidence,
                "source": source,
            })
        normalized.sort(key=lambda item: (item["person_ref"].lower(), item["relationship_role"]))
        return normalized

    def artifact_people(self, artifact_id: str) -> list[dict[str, Any]]:
        with self.connect() as c:
            rows = c.execute(
                """
                SELECT person_ref,relationship_role,confidence,source,actor,note,
                       created_at,updated_at
                FROM artifact_people
                WHERE artifact_id=?
                ORDER BY person_ref COLLATE NOCASE, relationship_role
                """,
                (artifact_id,),
            ).fetchall()
        return [dict(row) for row in rows]

    def artifact_people_revisions(self, artifact_id: str, *, limit: int = 100) -> list[dict[str, Any]]:
        limit = max(1, min(int(limit), 500))
        with self.connect() as c:
            rows = c.execute(
                """
                SELECT revision_id,artifact_id,people_json,actor,note,created_at
                FROM artifact_people_revisions
                WHERE artifact_id=?
                ORDER BY seq DESC LIMIT ?
                """,
                (artifact_id, limit),
            ).fetchall()
        output = []
        for row in rows:
            item = dict(row)
            item["people"] = json.loads(item.pop("people_json") or "[]")
            output.append(item)
        return output

    def replace_artifact_people(
        self,
        artifact_id: str,
        people: list[dict[str, Any]],
        *,
        actor: str = "operator",
        note: str = "",
    ) -> list[dict[str, Any]]:
        normalized = self._normalize_people(people)
        actor = str(actor or "operator").strip()[:128] or "operator"
        note = str(note or "")[:4000]
        now = utc_now()
        with self.connect() as c:
            artifact = c.execute(
                "SELECT job_id,status FROM artifacts WHERE id=?",
                (artifact_id,),
            ).fetchone()
            if artifact is None:
                raise KeyError(artifact_id)
            if str(artifact["status"] or "") == "SUPERSEDED":
                raise ValueError("superseded artifacts are immutable; edit the replacement artifact")
            c.execute("DELETE FROM artifact_people WHERE artifact_id=?", (artifact_id,))
            for item in normalized:
                c.execute(
                    """
                    INSERT INTO artifact_people(
                        artifact_id,person_ref,relationship_role,confidence,
                        source,actor,note,created_at,updated_at
                    ) VALUES(?,?,?,?,?,?,?,?,?)
                    """,
                    (
                        artifact_id,
                        item["person_ref"],
                        item["relationship_role"],
                        item["confidence"],
                        item["source"],
                        actor,
                        note,
                        now,
                        now,
                    ),
                )
            revision_id = "people_" + __import__("uuid").uuid4().hex
            c.execute(
                """
                INSERT INTO artifact_people_revisions(
                    revision_id,artifact_id,people_json,actor,note,created_at
                ) VALUES(?,?,?,?,?,?)
                """,
                (
                    revision_id,
                    artifact_id,
                    json.dumps(normalized, sort_keys=True),
                    actor,
                    note,
                    now,
                ),
            )
            c.execute(
                "UPDATE artifacts SET updated_at=? WHERE id=?",
                (now, artifact_id),
            )
            c.execute(
                "UPDATE jobs SET updated_at=? WHERE id=?",
                (now, artifact["job_id"]),
            )
            job_id = str(artifact["job_id"])
        self.event(
            job_id=job_id,
            artifact_id=artifact_id,
            event_type="ARTIFACT_PEOPLE_UPDATED",
            detail={
                "revision_id": revision_id,
                "people": normalized,
                "actor": actor,
                "note": note,
            },
        )
        self.reconcile_job(job_id)
        workflow = self.workflow_for_artifact(artifact_id)
        if workflow and workflow.get("work_state") == "completed":
            self.request_artifact_recycle(
                artifact_id,
                reason="artifact people assignment changed after completed projection",
                delta_hash=self.artifact_recycle_signature(artifact_id),
            )
        self.queue_projection_job(
            str(job_id),
            reason="artifact people assignment changed",
        )
        return self.artifact_people(artifact_id)

    def job_by_sha(self, sha256: str) -> Optional[dict[str, Any]]:
        with self.connect() as c:
            row = c.execute(
                "SELECT * FROM jobs WHERE source_sha256=?", (sha256,)
            ).fetchone()
        return self._row(row)

    def update_job_project(
        self,
        job_id: str,
        source_project: str | None,
        *,
        note: str = "",
    ) -> dict[str, Any]:
        project = str(source_project or "").strip()[:200] or None
        now = utc_now()
        with self.connect() as c:
            row = c.execute(
                "SELECT source_project FROM jobs WHERE id=?",
                (job_id,),
            ).fetchone()
            if row is None:
                raise KeyError(job_id)
            prior = row["source_project"]
            if (prior or None) == project:
                result = self.get_job(job_id, include_artifacts=True)
                if result is None:
                    raise KeyError(job_id)
                result["project_changed"] = False
                return result
            c.execute(
                "UPDATE jobs SET source_project=?, updated_at=? WHERE id=?",
                (project, now, job_id),
            )
        self.event(
            job_id=job_id,
            event_type="JOB_PROJECT_UPDATED",
            detail={
                "prior_source_project": prior,
                "source_project": project,
                "note": str(note or "")[:4000],
            },
        )
        self.queue_projection_job(job_id, reason="source project changed")
        result = self.get_job(job_id, include_artifacts=True)
        if result is None:
            raise KeyError(job_id)
        result["project_changed"] = True
        return result

    def reset_job_for_retry(
        self,
        job_id: str,
        *,
        source_path: str | None = None,
        source_project: str | None = None,
        note: str = "retry after incomplete/failed processing",
    ) -> dict[str, Any]:
        """Return a failed/interrupted job to PROCESSING without erasing lineage."""
        now = utc_now()
        with self.connect() as c:
            row = c.execute("SELECT status FROM jobs WHERE id=?", (job_id,)).fetchone()
            if row is None:
                raise KeyError(job_id)
            if row["status"] not in {"FAILED", "PROCESSING"}:
                raise ValueError("only FAILED or PROCESSING jobs can be reset for retry")
            if source_path is None:
                c.execute(
                    """
                    UPDATE jobs SET status='PROCESSING', disposition='PENDING',
                        summary_json='{}', error=NULL, source_project=COALESCE(?,source_project),
                        updated_at=?
                    WHERE id=?
                    """,
                    (source_project, now, job_id),
                )
            else:
                c.execute(
                    """
                    UPDATE jobs SET source_path=?, status='PROCESSING', disposition='PENDING',
                        summary_json='{}', error=NULL, source_project=COALESCE(?,source_project),
                        updated_at=?
                    WHERE id=?
                    """,
                    (source_path, source_project, now, job_id),
                )
        self.event(job_id=job_id, event_type="JOB_RETRY_STARTED", detail={"note": note})
        result = self.get_job(job_id, include_artifacts=True)
        if result is None:
            raise KeyError(job_id)
        return result

    def artifact_by_identity(self, job_id: str, relative_path: str, sha256: str) -> Optional[dict[str, Any]]:
        with self.connect() as c:
            row = c.execute(
                "SELECT * FROM artifacts WHERE job_id=? AND relative_path=? AND sha256=?",
                (job_id, relative_path, sha256),
            ).fetchone()
        return self._row(row)

    @staticmethod
    def _duplicate_manifest_paths(
        value: Any,
        *,
        project_relative_path: str,
    ) -> list[str]:
        values: list[str] = []
        if isinstance(value, list):
            values = [str(item or "") for item in value]
        elif isinstance(value, str):
            raw = value.strip()
            if raw:
                try:
                    decoded = json.loads(raw)
                except Exception:
                    decoded = None
                if isinstance(decoded, list):
                    values = [str(item or "") for item in decoded]
                else:
                    normalized = (
                        raw.replace("\r", "\n")
                        .replace("|", "\n")
                        .replace(";", "\n")
                        .replace(",", "\n")
                    )
                    values = normalized.split("\n")
        current = str(project_relative_path or "").replace("\\", "/").strip("/")
        if current:
            values.append(current)
        clean = sorted({
            str(item or "").replace("\\", "/").strip("/")
            for item in values
            if str(item or "").strip()
        })
        return clean

    def assign_evidence_anchor(
        self,
        artifact_id: str,
        *,
        content_sha256: str,
        occurrence_identity: str,
        trusted_manifest: bool = False,
        project_relative_path: str = "",
        duplicate_group_size: int = 1,
        duplicate_paths: Any = "",
        manifest_declared_credit: str | None = None,
    ) -> dict[str, Any]:
        """Assign one evidence anchor while preserving every source occurrence.

        Exact-byte duplicates share a content anchor. A trusted package may also
        declare a duplicate group spanning byte-different representations such
        as crops. The first occurrence claims the anchor; later occurrences get
        zero incremental evidentiary credit without being deleted.
        """
        artifact_id = str(artifact_id or "").strip()
        digest = str(content_sha256 or "").strip().lower()
        occurrence_identity = str(occurrence_identity or "").strip()
        if not artifact_id or not occurrence_identity:
            raise ValueError("artifact_id and occurrence_identity are required")
        if len(digest) != 64 or any(ch not in "0123456789abcdef" for ch in digest):
            raise ValueError("evidence governor requires a full sha256")
        try:
            group_size = max(1, int(duplicate_group_size or 1))
        except (TypeError, ValueError):
            group_size = 1

        group_paths = self._duplicate_manifest_paths(
            duplicate_paths,
            project_relative_path=project_relative_path,
        )
        if bool(trusted_manifest) and group_size > 1 and len(group_paths) > 1:
            group_seed = json.dumps(
                group_paths,
                sort_keys=True,
                ensure_ascii=False,
                separators=(",", ":"),
            ).encode("utf-8")
            group_digest = hashlib.sha256(group_seed).hexdigest()
            anchor_key = "trusted-manifest-group:" + group_digest
            anchor_basis = "trusted_manifest_duplicate_group"
        else:
            anchor_key = "content-sha256:" + digest
            anchor_basis = "exact_content_sha256"

        anchor_id = (
            "evidence-anchor-"
            + hashlib.sha256(anchor_key.encode("utf-8")).hexdigest()[:32]
        )
        now = utc_now()
        with self.connect() as c:
            artifact = c.execute(
                "SELECT id FROM artifacts WHERE id=?",
                (artifact_id,),
            ).fetchone()
            if artifact is None:
                raise KeyError(artifact_id)

            existing_occurrence = c.execute(
                """SELECT o.*,a.anchor_key,a.anchor_basis,
                          a.canonical_artifact_id,a.canonical_content_sha256
                   FROM evidence_occurrences o
                   JOIN evidence_anchors a ON a.anchor_id=o.anchor_id
                   WHERE o.artifact_id=?""",
                (artifact_id,),
            ).fetchone()
            if existing_occurrence is not None:
                row = dict(existing_occurrence)
                row["is_canonical_anchor"] = (
                    row["canonical_artifact_id"] == artifact_id
                )
                row["incremental_evidence_credit"] = float(
                    row["credit_value"]
                )
                row["duplicate_credit_decided"] = True
                row["schema"] = "MSC-EVIDENCE-GOVERNOR-DUPLICATE-1.0"
                return row

            c.execute(
                """INSERT OR IGNORE INTO evidence_anchors(
                       anchor_id,anchor_key,anchor_basis,
                       canonical_artifact_id,canonical_content_sha256,created_at
                   ) VALUES(?,?,?,?,?,?)""",
                (
                    anchor_id,
                    anchor_key,
                    anchor_basis,
                    artifact_id,
                    digest,
                    now,
                ),
            )
            anchor = c.execute(
                "SELECT * FROM evidence_anchors WHERE anchor_key=?",
                (anchor_key,),
            ).fetchone()
            if anchor is None:
                raise RuntimeError("evidence anchor claim failed")

            canonical_artifact_id = str(anchor["canonical_artifact_id"])
            is_canonical = canonical_artifact_id == artifact_id
            credit_status = (
                "canonical_anchor"
                if is_canonical
                else "zero_incremental_duplicate"
            )
            credit_value = 1.0 if is_canonical else 0.0
            duplicate_of = None if is_canonical else canonical_artifact_id
            decision_basis = (
                str(anchor["anchor_basis"])
                + (
                    ":first_occurrence"
                    if is_canonical
                    else ":existing_anchor"
                )
            )
            c.execute(
                """INSERT INTO evidence_occurrences(
                       artifact_id,anchor_id,occurrence_identity,
                       content_sha256,credit_status,credit_value,
                       duplicate_of_artifact_id,decision_basis,
                       manifest_declared_credit,created_at
                   ) VALUES(?,?,?,?,?,?,?,?,?,?)""",
                (
                    artifact_id,
                    str(anchor["anchor_id"]),
                    occurrence_identity,
                    digest,
                    credit_status,
                    credit_value,
                    duplicate_of,
                    decision_basis,
                    str(manifest_declared_credit or "").strip() or None,
                    now,
                ),
            )
            occurrence = c.execute(
                """SELECT o.*,a.anchor_key,a.anchor_basis,
                          a.canonical_artifact_id,a.canonical_content_sha256
                   FROM evidence_occurrences o
                   JOIN evidence_anchors a ON a.anchor_id=o.anchor_id
                   WHERE o.artifact_id=?""",
                (artifact_id,),
            ).fetchone()
        row = dict(occurrence)
        row["is_canonical_anchor"] = is_canonical
        row["incremental_evidence_credit"] = credit_value
        row["duplicate_credit_decided"] = True
        row["schema"] = "MSC-EVIDENCE-GOVERNOR-DUPLICATE-1.0"
        return row

    def restage_artifact(self, artifact_id: str, staged_path: str, *, note: str = "retry restage") -> dict[str, Any]:
        now = utc_now()
        with self.connect() as c:
            c.execute("BEGIN IMMEDIATE")
            row = c.execute("SELECT job_id,status FROM artifacts WHERE id=?", (artifact_id,)).fetchone()
            if row is None:
                raise KeyError(artifact_id)
            if row["status"] in {"REJECTED","SUPERSEDED"}:
                raise ValueError("terminal artifact cannot be restaged")
            c.execute(
                "UPDATE artifacts SET staged_path=?,updated_at=? WHERE id=?",
                (staged_path, now, artifact_id),
            )
            job_id = row["job_id"]
            c.execute("UPDATE ingest_staging_operation SET state='committed',updated_at=CURRENT_TIMESTAMP WHERE target_path=? AND job_id=? AND state='published'",(staged_path,job_id))
        self.event(
            job_id=job_id,
            artifact_id=artifact_id,
            event_type="ARTIFACT_RESTAGED",
            detail={"staged_path": staged_path, "note": note},
        )
        with self.connect() as c:
            row = c.execute("SELECT * FROM artifacts WHERE id=?", (artifact_id,)).fetchone()
        result = self._row(row)
        if result is None:
            raise KeyError(artifact_id)
        return result

    def create_job(
        self,
        *,
        job_id: str,
        source_name: str,
        source_path: str,
        source_sha256: str,
        size_bytes: int,
        source_project: Optional[str],
    ) -> dict[str, Any]:
        now = utc_now()
        with self.connect() as c:
            c.execute(
                """
                INSERT INTO jobs (
                    id, source_name, source_path, source_sha256, size_bytes,
                    source_project, status, disposition, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, 'PROCESSING', 'PENDING', ?, ?)
                """,
                (
                    job_id,
                    source_name,
                    source_path,
                    source_sha256,
                    size_bytes,
                    source_project,
                    now,
                    now,
                ),
            )
        self.event(job_id=job_id, event_type="JOB_CREATED", detail={"source_name": source_name})
        return self.get_job(job_id, include_artifacts=False)

    def add_artifact(self, artifact: dict[str, Any]) -> None:
        now = utc_now()
        with self.connect() as c:
            c.execute(
                """
                INSERT INTO artifacts (
                    id, job_id, relative_path, sha256, size_bytes, media_type,
                    artifact_type, domain, person_ref, confidence, proposed_route,
                    disposition, status, staged_path, reason, metadata_json,
                    created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    artifact["id"],
                    artifact["job_id"],
                    artifact["relative_path"],
                    artifact["sha256"],
                    int(artifact["size_bytes"]),
                    artifact["media_type"],
                    artifact["artifact_type"],
                    artifact["domain"],
                    artifact.get("person_ref"),
                    float(artifact["confidence"]),
                    artifact["proposed_route"],
                    artifact["disposition"],
                    artifact.get("status", "STAGED"),
                    artifact.get("staged_path"),
                    artifact["reason"],
                    json.dumps(artifact.get("metadata", {}), sort_keys=True),
                    now,
                    now,
                ),
            )
            c.execute("UPDATE ingest_staging_operation SET state='committed',updated_at=CURRENT_TIMESTAMP WHERE target_path=? AND job_id=? AND state='published'",(artifact.get("staged_path"),artifact["job_id"]))
            initial_people: list[tuple[str, str, float, str]] = []
            if artifact.get("person_ref"):
                initial_people.append((
                    str(artifact["person_ref"]),
                    "subject",
                    float(artifact.get("confidence", 0.5)),
                    "classifier",
                ))
            metadata = artifact.get("metadata") if isinstance(artifact.get("metadata"), dict) else {}
            package = metadata.get("package") if isinstance(metadata.get("package"), dict) else {}
            related = metadata.get("related_person_refs")
            if not isinstance(related, list):
                related = package.get("related_person_refs") if isinstance(package.get("related_person_refs"), list) else []
            trusted = bool(package.get("trusted_package_manifest"))
            for value in related:
                person_ref = str(value or "").strip()
                if person_ref:
                    initial_people.append((
                        person_ref,
                        "participant",
                        0.99 if trusted else float(artifact.get("confidence", 0.5)),
                        "trusted_package_manifest" if trusted else "classifier_metadata",
                    ))
            seen: set[tuple[str, str]] = set()
            for person_ref, role, confidence, source in initial_people:
                key = (person_ref, role)
                if key in seen:
                    continue
                seen.add(key)
                c.execute(
                    """
                    INSERT OR IGNORE INTO artifact_people(
                        artifact_id,person_ref,relationship_role,confidence,
                        source,actor,note,created_at,updated_at
                    ) VALUES(?,?,?,?,?,?,?,?,?)
                    """,
                    (
                        artifact["id"], person_ref, role, confidence, source,
                        "ingest", "initial ingest relationship", now, now,
                    ),
                )
            stage, work_state = self._workflow_from_artifact(
                artifact.get("status", "STAGED"),
                artifact.get("disposition", ""),
            )
            c.execute(
                """
                INSERT OR REPLACE INTO artifact_workflow(
                    artifact_id,job_id,stage,work_state,pass_no,recycle_count,
                    max_recycles,last_delta_hash,no_op_count,blocked_reason,
                    last_error,completed_at,retired_at,created_at,updated_at
                ) VALUES(?,?,?,?,1,0,3,NULL,0,'','',NULL,NULL,?,?)
                """,
                (
                    artifact["id"],
                    artifact["job_id"],
                    stage,
                    work_state,
                    now,
                    now,
                ),
            )

    def replace_artifact_metadata(
        self,
        artifact_id: str,
        metadata: dict[str, Any],
        *,
        note: str = "",
        queue_projection: bool = True,
    ) -> dict[str, Any]:
        now = utc_now()
        with self.connect() as c:
            current_row = c.execute(
                "SELECT * FROM artifacts WHERE id=?",
                (artifact_id,),
            ).fetchone()
            if current_row is None:
                raise KeyError(artifact_id)
            job_id = str(current_row["job_id"])
            try:
                current_metadata = json.loads(
                    current_row["metadata_json"] or "{}"
                )
            except json.JSONDecodeError:
                current_metadata = {}
            # Original staging receipts are write-once, including unknown future versions.
            replacement = dict(metadata or {})
            for receipt_key in ("classification_receipt", "route_trace", "extraction_coverage", "binary_metadata"):
                replacement.pop(receipt_key, None)
                if isinstance(current_metadata, dict) and receipt_key in current_metadata:
                    replacement[receipt_key] = current_metadata[receipt_key]
            normalized_json = json.dumps(replacement, sort_keys=True)
            current_json = json.dumps(
                current_metadata
                if isinstance(current_metadata, dict)
                else {},
                sort_keys=True,
            )
            if current_json == normalized_json:
                result = self._row(current_row)
                if result is None:
                    raise KeyError(artifact_id)
                result["metadata_changed"] = False
                return result

            c.execute(
                "UPDATE artifacts SET metadata_json=?, updated_at=? WHERE id=?",
                (normalized_json, now, artifact_id),
            )
            updated = c.execute(
                "SELECT * FROM artifacts WHERE id=?",
                (artifact_id,),
            ).fetchone()
        self.event(
            job_id=job_id,
            artifact_id=artifact_id,
            event_type="ARTIFACT_METADATA_UPDATED",
            detail={"note": note},
        )
        result = self._row(updated)
        if result is None:
            raise KeyError(artifact_id)
        result["metadata_changed"] = True
        workflow = self.workflow_for_artifact(artifact_id)
        if workflow and workflow.get("work_state") == "completed":
            self.request_artifact_recycle(
                artifact_id,
                reason="artifact metadata changed after completed projection",
                delta_hash=self.artifact_recycle_signature(artifact_id),
            )
        if queue_projection:
            self.queue_projection_job(
                job_id,
                reason="artifact metadata changed",
            )
        return result

    def supersede_unresolved_by_sha(
        self,
        sha256: str,
        *,
        winner_artifact_id: str,
        winner_job_id: str,
    ) -> list[str]:
        """Retire older unresolved copies when trusted package provenance arrives.

        This is deliberately narrow: only STAGED REVIEW_REQUIRED/QUARANTINE
        artifacts with identical bytes in other jobs are superseded. Approved,
        rejected, or already package-resolved artifacts are never rewritten.
        """
        now = utc_now()
        superseded: list[str] = []
        affected_jobs: set[str] = set()
        with self.connect() as c:
            rows = c.execute(
                """
                SELECT id, job_id, metadata_json
                FROM artifacts
                WHERE sha256=? AND job_id<>? AND status='STAGED'
                  AND disposition IN ('REVIEW_REQUIRED','QUARANTINE')
                """,
                (sha256, winner_job_id),
            ).fetchall()
            for row in rows:
                try:
                    metadata = json.loads(row["metadata_json"] or "{}")
                except json.JSONDecodeError:
                    metadata = {}
                package = metadata.get("package") if isinstance(metadata, dict) else None
                if isinstance(package, dict) and package.get("trusted_package_manifest"):
                    continue
                c.execute(
                    """
                    UPDATE artifacts
                    SET status='SUPERSEDED',
                        disposition='SUPERSEDED_BY_TRUSTED_PACKAGE',
                        reason=reason || '; superseded by trusted package artifact ' || ?,
                        updated_at=?
                    WHERE id=?
                    """,
                    (winner_artifact_id, now, row["id"]),
                )
                superseded.append(str(row["id"]))
                affected_jobs.add(str(row["job_id"]))

        for artifact_id in superseded:
            self.event(
                artifact_id=artifact_id,
                event_type="ARTIFACT_SUPERSEDED",
                detail={
                    "winner_artifact_id": winner_artifact_id,
                    "winner_job_id": winner_job_id,
                    "sha256": sha256,
                    "reason": "trusted package supplied stronger provenance for identical bytes",
                },
            )
        for job_id in affected_jobs:
            self.reconcile_job(job_id)
        return superseded

    def finish_job(
        self,
        job_id: str,
        *,
        status: str,
        disposition: str,
        summary: dict[str, Any],
        error: Optional[str] = None,
    ) -> None:
        now = utc_now()
        with self.connect() as c:
            c.execute(
                """
                UPDATE jobs
                SET status=?, disposition=?, summary_json=?, error=?, updated_at=?
                WHERE id=?
                """,
                (status, disposition, json.dumps(summary, sort_keys=True), error, now, job_id),
            )
        self.event(
            job_id=job_id,
            event_type="JOB_FINISHED",
            detail={"status": status, "disposition": disposition, "error": error},
        )

    def patch_job_summary(
        self,
        job_id: str,
        patch: dict[str, Any],
        *,
        event_type: str | None = None,
    ) -> dict[str, Any]:
        now = utc_now()
        with self.connect() as c:
            row = c.execute(
                "SELECT summary_json FROM jobs WHERE id=?",
                (job_id,),
            ).fetchone()
            if row is None:
                raise KeyError(job_id)
            try:
                summary = json.loads(row["summary_json"] or "{}")
            except json.JSONDecodeError:
                summary = {}
            if not isinstance(summary, dict):
                summary = {}
            summary.update(dict(patch or {}))
            c.execute(
                "UPDATE jobs SET summary_json=?, updated_at=? WHERE id=?",
                (json.dumps(summary, sort_keys=True), now, job_id),
            )
        if event_type:
            self.event(
                job_id=job_id,
                event_type=event_type,
                detail={"summary_patch": patch},
            )
        result = self.get_job(job_id, include_artifacts=True)
        if result is None:
            raise KeyError(job_id)
        return result

    def reconcile_job(self, job_id: str) -> dict[str, Any]:
        """Recompute parent job state from current artifact review state.

        Ingest jobs begin as STAGED, but artifact decisions may later resolve every
        child. Keep the parent aggregate truthful so completed review work does not
        remain displayed as permanently STAGED / REVIEW_REQUIRED.
        """
        now = utc_now()
        with self.connect() as c:
            c.execute("BEGIN IMMEDIATE")
            job_row = c.execute("SELECT * FROM jobs WHERE id=?", (job_id,)).fetchone()
            if job_row is None:
                raise KeyError(job_id)

            current_status = str(job_row["status"] or "")
            current_disposition = str(job_row["disposition"] or "")
            if current_status in {"PROCESSING", "FAILED"}:
                result = self._row(job_row)
                if result is None:
                    raise KeyError(job_id)
                return result

            rows = c.execute(
                """
                SELECT status, disposition, COUNT(*) AS n
                FROM artifacts
                WHERE job_id=?
                GROUP BY status, disposition
                """,
                (job_id,),
            ).fetchall()

            total = sum(int(row["n"]) for row in rows)
            approved = sum(int(row["n"]) for row in rows if row["status"] == "APPROVED")
            rejected = sum(int(row["n"]) for row in rows if row["status"] == "REJECTED")
            superseded = sum(int(row["n"]) for row in rows if row["status"] == "SUPERSEDED")
            staged = sum(int(row["n"]) for row in rows if row["status"] == "STAGED")
            review_required = sum(
                int(row["n"])
                for row in rows
                if row["status"] == "STAGED" and row["disposition"] == "REVIEW_REQUIRED"
            )
            quarantine = sum(
                int(row["n"])
                for row in rows
                if row["status"] == "STAGED" and row["disposition"] == "QUARANTINE"
            )
            auto_stage = sum(
                int(row["n"])
                for row in rows
                if row["status"] == "STAGED" and row["disposition"] == "AUTO_STAGE"
            )

            if total == 0:
                status = job_row["status"]
                disposition = job_row["disposition"]
            elif quarantine:
                status = "STAGED"
                disposition = "QUARANTINE"
            elif review_required:
                status = "STAGED"
                disposition = "REVIEW_REQUIRED"
            elif staged:
                status = "STAGED"
                disposition = "AUTO_STAGE"
            elif approved:
                status = "APPROVED"
                disposition = "APPROVED_FOR_DOWNSTREAM_IMPORT"
            elif superseded and superseded + rejected == total:
                status = "SUPERSEDED"
                disposition = "SUPERSEDED_BY_TRUSTED_PACKAGE"
            else:
                status = "REJECTED"
                disposition = "REJECTED"

            try:
                summary = json.loads(job_row["summary_json"] or "{}")
            except json.JSONDecodeError:
                summary = {}
            if not isinstance(summary, dict):
                summary = {}
            summary.update(
                {
                    "artifact_count": total,
                    "staged_count": staged,
                    "approved_count": approved,
                    "rejected_count": rejected,
                    "superseded_count": superseded,
                    "review_required_count": review_required,
                    "quarantine_count": quarantine,
                    "auto_stage_count": auto_stage,
                }
            )

            c.execute(
                """
                UPDATE jobs
                SET status=?, disposition=?, summary_json=?, updated_at=?
                WHERE id=?
                """,
                (status, disposition, json.dumps(summary, sort_keys=True), now, job_id),
            )

        if status != current_status or disposition != current_disposition:
            self.event(
                job_id=job_id,
                event_type="JOB_STATE_RECONCILED",
                detail={
                    "previous_status": current_status,
                    "previous_disposition": current_disposition,
                    "status": status,
                    "disposition": disposition,
                    "artifact_count": total,
                    "staged_count": staged,
                    "approved_count": approved,
                    "rejected_count": rejected,
                    "review_required_count": review_required,
                    "quarantine_count": quarantine,
                },
            )
        result = self.get_job(job_id, include_artifacts=True)
        if result is None:
            raise KeyError(job_id)
        for artifact in result.get("artifacts") or []:
            if isinstance(artifact, dict) and artifact.get("id"):
                self.reconcile_artifact_workflow(str(artifact["id"]))
        return result

    def start_review_reconciliation_pass(self):
        """Resume incomplete pass; begin a new pass only after prior completion."""
        with self.connect() as c:
            c.execute("BEGIN IMMEDIATE")
            c.execute("""INSERT INTO ingest_review_reconcile_checkpoint VALUES(1,'',0,?)
                ON CONFLICT(singleton) DO UPDATE SET last_job_id='',complete=0,updated_at=excluded.updated_at
                WHERE complete=1""",(utc_now(),))

    def reconcile_jobs_checkpointed(self, *, limit=100):
        """Checkpoint only after successful job reconciliation. Replay is safe."""
        limit=max(1,min(int(limit),1000))
        with self.connect() as c:
            checkpoint=c.execute("SELECT last_job_id,complete FROM ingest_review_reconcile_checkpoint WHERE singleton=1").fetchone()
            if checkpoint is None:
                raise ValueError("reconciliation pass not initialized")
            cursor=str(checkpoint[0])
            if checkpoint[1]:
                return {"reconciled":0,"last_id":cursor,"complete":True}
            ids=[str(row[0]) for row in c.execute("SELECT id FROM jobs WHERE id>? ORDER BY id LIMIT ?",(cursor,limit))]
        count=0
        for ident in ids:
            self.reconcile_job(ident)
            with self.connect() as c:
                changed=c.execute("""UPDATE ingest_review_reconcile_checkpoint SET last_job_id=?,updated_at=?
                    WHERE singleton=1 AND last_job_id=? AND complete=0""",(ident,utc_now(),cursor)).rowcount
                if changed != 1:
                    raise RuntimeError("reconciliation checkpoint changed concurrently")
            cursor=ident
            count+=1
        complete=len(ids)<limit
        if complete:
            with self.connect() as c:
                changed=c.execute("""UPDATE ingest_review_reconcile_checkpoint SET complete=1,updated_at=?
                    WHERE singleton=1 AND last_job_id=? AND complete=0""",(utc_now(),cursor)).rowcount
                if changed != 1:
                    raise RuntimeError("reconciliation checkpoint changed concurrently")
        return {"reconciled":count,"last_id":cursor,"complete":complete}

    def reconcile_jobs_batch(
        self,
        *,
        after_id: str = "",
        limit: int = 100,
    ) -> dict[str, Any]:
        """Reconcile a bounded primary-key page of historical jobs."""
        limit = max(1, min(int(limit), 1000))
        cursor = str(after_id or "")
        with self.connect() as c:
            rows = c.execute(
                """
                SELECT id
                FROM jobs
                WHERE id > ?
                ORDER BY id
                LIMIT ?
                """,
                (cursor, limit),
            ).fetchall()
        job_ids = [str(row["id"]) for row in rows]
        for job_id in job_ids:
            self.reconcile_job(job_id)
        last_id = job_ids[-1] if job_ids else cursor
        return {
            "reconciled": len(job_ids),
            "last_id": last_id,
            "complete": len(job_ids) < limit,
        }

    def reconcile_all_jobs(self) -> int:
        """Backfill stale parent job state after an upgrade or restart."""
        with self.connect() as c:
            job_ids = [str(row["id"]) for row in c.execute("SELECT id FROM jobs").fetchall()]
        for job_id in job_ids:
            self.reconcile_job(job_id)
        return len(job_ids)

    def update_job_status(self, job_id: str, status: str, *, note: str = "") -> bool:
        now = utc_now()
        with self.connect() as c:
            cur = c.execute(
                "UPDATE jobs SET status=?, updated_at=? WHERE id=?",
                (status, now, job_id),
            )
            changed = cur.rowcount > 0
        if changed:
            self.event(job_id=job_id, event_type="JOB_STATUS_CHANGED", detail={"status": status, "note": note})
            self.queue_projection_job(
                job_id,
                reason="job status changed",
            )
        return changed

    def update_artifact_status(
        self,
        artifact_id: str,
        *,
        status: str,
        disposition: Optional[str] = None,
        note: str = "",
    ) -> bool:
        now = utc_now()
        with self.connect() as c:
            row = c.execute("SELECT job_id FROM artifacts WHERE id=?", (artifact_id,)).fetchone()
            if not row:
                return False
            if disposition is None:
                cur = c.execute(
                    "UPDATE artifacts SET status=?, updated_at=? WHERE id=?",
                    (status, now, artifact_id),
                )
            else:
                cur = c.execute(
                    "UPDATE artifacts SET status=?, disposition=?, updated_at=? WHERE id=?",
                    (status, disposition, now, artifact_id),
                )
            changed = cur.rowcount > 0
            job_id = row["job_id"]
        if changed:
            self.event(
                job_id=job_id,
                artifact_id=artifact_id,
                event_type="ARTIFACT_STATUS_CHANGED",
                detail={"status": status, "disposition": disposition, "note": note},
            )
            self.reconcile_artifact_workflow(artifact_id)
            self.reconcile_job(str(job_id))
            self.queue_projection_job(
                str(job_id),
                reason="artifact status changed",
            )
        return changed

    def queue_projection_job(
        self,
        job_id: str,
        *,
        reason: str,
        max_attempts: int = 12,
    ) -> dict[str, Any]:
        job_id = str(job_id or "").strip()
        if not job_id:
            raise ValueError("job_id is required")
        max_attempts = max(1, min(int(max_attempts), 100))
        now = utc_now()
        with self.connect() as c:
            exists = c.execute(
                "SELECT 1 FROM jobs WHERE id=?",
                (job_id,),
            ).fetchone()
            if exists is None:
                raise KeyError(job_id)
            c.execute(
                """
                INSERT INTO projection_outbox(
                    job_id,generation,reason,status,attempts,max_attempts,
                    next_attempt_at,last_error,created_at,updated_at,delivered_at
                ) VALUES(?,1,?,'pending',0,?,?,'',?,?,NULL)
                ON CONFLICT(job_id) DO UPDATE SET
                    generation=projection_outbox.generation+1,
                    reason=excluded.reason,
                    status='pending',
                    attempts=CASE WHEN projection_outbox.status='pending' THEN projection_outbox.attempts ELSE 0 END,
                    max_attempts=CASE WHEN projection_outbox.status='pending' THEN projection_outbox.max_attempts ELSE excluded.max_attempts END,
                    next_attempt_at=CASE WHEN projection_outbox.status='pending' THEN projection_outbox.next_attempt_at ELSE excluded.next_attempt_at END,
                    last_error=CASE WHEN projection_outbox.status='pending' THEN projection_outbox.last_error ELSE '' END,
                    updated_at=excluded.updated_at,
                    delivered_at=NULL
                WHERE projection_outbox.status IN ('pending','delivered')
                """,
                (
                    job_id,
                    str(reason or "")[:500],
                    max_attempts,
                    now,
                    now,
                    now,
                ),
            )
            row = c.execute(
                "SELECT * FROM projection_outbox WHERE job_id=?",
                (job_id,),
            ).fetchone()
        self.event(
            job_id=job_id,
            event_type="MASTER_PROJECTION_QUEUED",
            detail={
                "reason": str(reason or "")[:500],
                "generation": int(row["generation"] or 1),
            },
        )
        return dict(row)

    def projection_outbox_due(
        self,
        *,
        limit: int = 20,
    ) -> list[dict[str, Any]]:
        limit = max(1, min(int(limit), 100))
        now = utc_now()
        with self.connect() as c:
            rows = c.execute(
                """
                SELECT * FROM projection_outbox
                WHERE status='pending' AND next_attempt_at<=?
                  AND NOT EXISTS (SELECT 1 FROM jobs j WHERE j.id=projection_outbox.job_id AND j.status IN ('FAILED','PROCESSING'))
                ORDER BY next_attempt_at,updated_at,job_id
                LIMIT ?
                """,
                (now, limit),
            ).fetchall()
        return [dict(row) for row in rows]

    def claim_projection(self,job_id,*,now=None):
        with self.connect() as c:
            c.execute("BEGIN IMMEDIATE")
            return claim(c,job_id,now=now)

    def begin_projection_dispatch(self,job_id,generation,token):
        with self.connect() as c:
            c.execute("BEGIN IMMEDIATE")
            return begin_dispatch(c,job_id,generation,token)

    def record_projection_outbox_attempt(self,job_id,*,generation,ok,error="",failed_artifact_ids=None,
                                         lease_token=None,reason_code="legacy_unknown",retry_after_seconds=None):
        # Legacy callers cannot acknowledge a real leased worker's attempt.
        with self.connect() as c:
            c.execute("BEGIN IMMEDIATE")
            if lease_token is None:
                row=c.execute("SELECT * FROM projection_outbox WHERE job_id=?",(job_id,)).fetchone()
                if row is None:
                    raise KeyError(job_id)
                return {**dict(row),"acknowledgement_ignored":True,"reason":"lease_required"}
            result=acknowledge(c,job_id,generation,lease_token,ok=ok,reason_code=reason_code,
                               failed_ids=tuple(sorted(set(failed_artifact_ids or [])))[:500],retry_after_seconds=retry_after_seconds)
            if not result.get("acknowledgement_ignored"):
                event_type={"delivered":"MASTER_PROJECTION_DELIVERED","dead_letter":"MASTER_PROJECTION_DEAD_LETTER"}.get(result["status"],"MASTER_PROJECTION_RETRY_SCHEDULED")
                c.execute("INSERT INTO audit_events(job_id,artifact_id,event_type,detail_json,created_at) VALUES(?,?,?,?,?)",
                    (job_id,None,event_type,json.dumps({"generation":generation,"attempts":result["attempts"],"reason_code":result["last_error"]}),utc_now()))
            return result

    def projection_outbox_retry(self, job_id: str) -> dict[str, Any]:
        # The old reset endpoint is intentionally no longer an authorization path.
        raise ValueError("explicit_scoped_replay_preview_and_authorization_required")

    def cancel_projection(self,job_id,generation,key):
        with self.connect() as c:
            c.execute("BEGIN IMMEDIATE")
            return cancel(c,job_id,generation,key)

    def projection_dead_letters(self,job_id,*,limit=50,before_generation=None):
        with self.connect() as c:
            return dead_letter_inventory(c,job_id,limit=limit,before_generation=before_generation)

    def projection_replay_snapshot(self,job_id,generation):
        with self.connect() as c:
            c.execute("BEGIN")
            return replay_snapshot(c,job_id,generation)

    def projection_replay_receipt(self,job_id,generation,key,preview_token):
        with self.connect() as c:
            _,receipt=owner_request(c,job_id,key,{"action":"replay","generation":generation,"preview_token":preview_token})
            return receipt

    def authorize_projection_replay(self,job_id,generation,key,preview_token):
        with self.connect() as c:
            c.execute("BEGIN IMMEDIATE")
            return replay_commit(c,job_id,generation,key,preview_token)

    def projection_outbox_inventory(
        self,
        *,
        status: str | None = None,
        limit: int = 100,
        offset: int = 0,
    ) -> dict[str, Any]:
        limit = max(1, min(int(limit), 500))
        offset = max(0, int(offset))
        normalized_status = str(status or "").strip().lower() or None
        if normalized_status and normalized_status not in {
            "pending", "delivered", "dead_letter", "cancelled"
        }:
            raise ValueError("unsupported projection outbox status")
        where = " WHERE p.status=?" if normalized_status else ""
        args: list[Any] = [normalized_status] if normalized_status else []
        with self.connect() as c:
            total = int(
                c.execute(
                    "SELECT COUNT(*) FROM projection_outbox p" + where,
                    tuple(args),
                ).fetchone()[0]
            )
            rows = c.execute(
                """
                SELECT
                    p.*,
                    j.source_name,
                    j.source_project,
                    j.status AS job_status,
                    j.disposition AS job_disposition
                FROM projection_outbox p
                JOIN jobs j ON j.id=p.job_id
                """
                + where
                + """
                ORDER BY
                    CASE p.status
                        WHEN 'dead_letter' THEN 0
                        WHEN 'pending' THEN 1
                        ELSE 2
                    END,
                    p.updated_at DESC,p.job_id
                LIMIT ? OFFSET ?
                """,
                (*args, limit, offset),
            ).fetchall()
        items = [dict(row) for row in rows]
        next_offset = offset + len(items)
        return {
            "total": total,
            "offset": offset,
            "limit": limit,
            "items": items,
            "next_offset": next_offset if next_offset < total else None,
            "complete": next_offset >= total,
        }

    def projection_outbox_counts(self) -> dict[str, int]:
        with self.connect() as c:
            rows = c.execute(
                """
                SELECT status,COUNT(*) AS n
                FROM projection_outbox
                GROUP BY status
                """
            ).fetchall()
        counts = {str(row["status"]): int(row["n"]) for row in rows}
        return {
            "projection_outbox_pending": counts.get("pending", 0),
            "projection_outbox_dead_letter": counts.get("dead_letter", 0),
            "projection_outbox_delivered": counts.get("delivered", 0),
            "projection_outbox_cancelled": counts.get("cancelled", 0),
        }

    def event(
        self,
        *,
        event_type: str,
        detail: Optional[dict[str, Any]] = None,
        job_id: Optional[str] = None,
        artifact_id: Optional[str] = None,
    ) -> None:
        with self.connect() as c:
            c.execute(
                """
                INSERT INTO audit_events(job_id, artifact_id, event_type, detail_json, created_at)
                VALUES (?, ?, ?, ?, ?)
                """,
                (
                    job_id,
                    artifact_id,
                    event_type,
                    json.dumps(detail or {}, sort_keys=True),
                    utc_now(),
                ),
            )

    def get_job(self, job_id: str, *, include_artifacts: bool = True) -> Optional[dict[str, Any]]:
        with self.connect() as c:
            job_row = c.execute("SELECT * FROM jobs WHERE id=?", (job_id,)).fetchone()
            if not job_row:
                return None
            job = self._row(job_row)
            if include_artifacts:
                rows = c.execute(
                    "SELECT * FROM artifacts WHERE job_id=? ORDER BY created_at, relative_path",
                    (job_id,),
                ).fetchall()
                job["artifacts"] = [self._row(row) for row in rows]
        return job

    def job_inventory(
        self,
        *,
        status: Optional[str] = None,
        limit: int = 100,
        offset: int = 0,
    ) -> dict[str, Any]:
        limit = max(1, min(int(limit), 500))
        offset = max(0, int(offset))
        with self.connect() as c:
            if status:
                total = int(
                    c.execute(
                        "SELECT COUNT(*) FROM jobs WHERE status=?",
                        (status,),
                    ).fetchone()[0]
                )
                rows = c.execute(
                    """
                    SELECT * FROM jobs
                    WHERE status=?
                    ORDER BY updated_at DESC, id DESC
                    LIMIT ? OFFSET ?
                    """,
                    (status, limit, offset),
                ).fetchall()
            else:
                total = int(c.execute("SELECT COUNT(*) FROM jobs").fetchone()[0])
                rows = c.execute(
                    """
                    SELECT * FROM jobs
                    ORDER BY updated_at DESC, id DESC
                    LIMIT ? OFFSET ?
                    """,
                    (limit, offset),
                ).fetchall()
        jobs = [self._row(row) for row in rows]
        next_offset = offset + len(jobs)
        return {
            "total": total,
            "offset": offset,
            "limit": limit,
            "jobs": jobs,
            "next_offset": next_offset if next_offset < total else None,
            "complete": next_offset >= total,
        }

    def list_jobs(
        self,
        *,
        status: Optional[str] = None,
        limit: int = 100,
    ) -> list[dict[str, Any]]:
        return self.job_inventory(
            status=status,
            limit=limit,
            offset=0,
        )["jobs"]

    def artifact_inventory(
        self,
        *,
        limit: int = 5000,
        offset: int = 0,
    ) -> dict[str, Any]:
        """Return a lightweight, pageable inventory for cross-service reconciliation."""
        limit = max(1, min(int(limit), 10000))
        offset = max(0, int(offset))
        with self.connect() as c:
            total = int(c.execute("SELECT COUNT(*) FROM artifacts").fetchone()[0])
            rows = c.execute(
                """
                SELECT id,job_id,status,disposition
                FROM artifacts
                ORDER BY id
                LIMIT ? OFFSET ?
                """,
                (limit, offset),
            ).fetchall()
        artifacts = [
            {
                "id": str(row["id"]),
                "job_id": str(row["job_id"]),
                "status": str(row["status"] or ""),
                "disposition": str(row["disposition"] or ""),
            }
            for row in rows
            if str(row["id"] or "").strip()
        ]
        artifact_ids = [item["id"] for item in artifacts]
        projectable_ids = [
            item["id"]
            for item in artifacts
            if item["status"].upper() == "APPROVED"
            or (
                item["status"].upper() == "STAGED"
                and item["disposition"].upper() == "AUTO_STAGE"
            )
        ]
        review_ids = [
            item["id"]
            for item in artifacts
            if item["status"].upper() == "STAGED"
            and item["disposition"].upper() == "REVIEW_REQUIRED"
        ]
        retired_ids = [
            item["id"]
            for item in artifacts
            if item["status"].upper() in {"REJECTED", "SUPERSEDED"}
        ]
        next_offset = offset + len(artifact_ids)
        return {
            "total": total,
            "offset": offset,
            "limit": limit,
            "artifact_ids": artifact_ids,
            "artifacts": artifacts,
            "projectable_artifact_ids": projectable_ids,
            "review_artifact_ids": review_ids,
            "retired_artifact_ids": retired_ids,
            "next_offset": next_offset if next_offset < total else None,
            "complete": next_offset >= total,
        }

    def queue_counts(self) -> dict[str, int]:
        with self.connect() as c:
            # Historical and active artifact metrics share one SQLite snapshot.
            c.execute("BEGIN")
            rows = c.execute(
                "SELECT status, COUNT(*) AS n FROM jobs GROUP BY status"
            ).fetchall()
            arows = c.execute(
                "SELECT disposition, COUNT(*) AS n FROM artifacts GROUP BY disposition"
            ).fetchall()
            active = active_queue_fields(c)
        return {
            "jobs_total": sum(int(r["n"]) for r in rows),
            **{f"jobs_{r['status'].lower()}": int(r["n"]) for r in rows},
            # Keep historical fields for older clients. New active fields are explicit.
            **{f"artifacts_{r['disposition'].lower()}": int(r["n"]) for r in arows},
            **active,
            **self.workflow_counts(),
            **self.projection_outbox_counts(),
        }

    def list_events(self, *, job_id: Optional[str] = None, limit: int = 200) -> list[dict[str, Any]]:
        limit = max(1, min(int(limit), 1000))
        with self.connect() as c:
            if job_id:
                rows = c.execute(
                    "SELECT * FROM audit_events WHERE job_id=? ORDER BY seq DESC LIMIT ?",
                    (job_id, limit),
                ).fetchall()
            else:
                rows = c.execute(
                    "SELECT * FROM audit_events ORDER BY seq DESC LIMIT ?",
                    (limit,),
                ).fetchall()
        return [self._row(row) for row in rows]
