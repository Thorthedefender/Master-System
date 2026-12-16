from __future__ import annotations

import uuid
import json
from pathlib import PurePosixPath
from typing import Any, Optional

from msc_ingest_store import IngestStore, utc_now
from msc_ingest_duplicate_review import duplicate_review_context
from msc_ingest_review_evidence import AUDIT_SCHEMA, aggregate_export, record_notification
from msc_ingest_review_control import (revision_for, check_revision, validate_request_key,
    request_fingerprint, batch_exclusion, batch_items, preview, queue_page)


_ALLOWED_ACTIONS = {"APPROVE", "REROUTE", "REJECT"}

from msc_ingest_route_contract import (ROUTING_DESTINATIONS as _ROUTING_DESTINATIONS,
    validate_owner_route, route_parts, builtin_destination)


def routing_options() -> list[dict[str, Any]]:
    return [
        {"destination": key, **value}
        for key, value in _ROUTING_DESTINATIONS.items()
    ]


def route_for_destination(
    destination: str,
    person_ref: Optional[str] = None,
) -> str:
    destination = str(destination or "").strip().lower()
    if destination not in _ROUTING_DESTINATIONS:
        raise ValueError("unsupported ingest destination")
    person_ref = normalize_person_ref(person_ref)
    if destination == "unclassified":
        return "review/unclassified"
    if destination == "calibration":
        return "calibration/candidates"
    if destination == "archive":
        return "archive/project"
    suffix = person_ref or "unassigned"
    if _ROUTING_DESTINATIONS[destination].get("candidate"):
        return f"{destination}/candidates/{suffix}"
    return f"{destination}/{suffix}"


def effective_domain_for_route(route: str, fallback: str = "unclassified") -> str:
    parts = [
        part.strip().lower()
        for part in str(route or "").replace("\\", "/").split("/")
        if part.strip()
    ]
    fallback_domain = (
        str(fallback or "unclassified").strip().lower() or "unclassified"
    )
    if not parts:
        return fallback_domain
    first = parts[0]
    if first == "review":
        return "unclassified"
    if first in {"people", "person"}:
        # Legacy person-scoped routes use people/<person>/<domain>/...
        # Preserve person scope and recover the nested destination when present.
        for part in parts[2:]:
            if part in _ROUTING_DESTINATIONS and part not in {
                "people", "person", "unclassified"
            }:
                return part
        return fallback_domain
    return first if first in _ROUTING_DESTINATIONS else fallback_domain


def artifact_type_for_domain(domain: str, fallback: str) -> str:
    domain = str(domain or "").strip().lower()
    if domain in {"financial", "medical", "calendar", "relational"}:
        return f"{domain}_candidate"
    if domain == "calibration":
        return "calibration_candidate"
    if domain == "growth":
        return "growth_data"
    if domain == "timeline":
        return "timeline_or_event_data"
    if domain == "knowledge":
        return "knowledge_artifact"
    if domain == "person":
        return "person_artifact"
    if domain == "multimodal":
        return str(fallback or "media_artifact")
    if domain == "unclassified":
        return "unknown_artifact"
    return str(fallback or "unknown_artifact")


def route_is_explicitly_unassigned(route: Optional[str]) -> bool:
    parts = [
        part.strip().lower()
        for part in str(route or "").replace("\\", "/").split("/")
        if part.strip()
    ]
    return bool(parts) and parts[-1] == "unassigned"


def route_is_person_scoped(route: Optional[str]) -> bool:
    parts = [
        part.strip().lower()
        for part in str(route or "").replace("\\", "/").split("/")
        if part.strip()
    ]
    if parts and parts[0] in {"people", "person"}:
        return True
    domain = effective_domain_for_route(str(route or ""), "unclassified")
    return bool(
        (_ROUTING_DESTINATIONS.get(domain) or {}).get("person_scoped")
    )


def decision_person_is_authoritative(
    decision: Optional[dict[str, Any]],
) -> bool:
    if not decision:
        return False
    route = decision.get("route")
    return (
        route_is_explicitly_unassigned(route)
        or not route_is_person_scoped(route)
        or bool(str(decision.get("person_ref") or "").strip())
    )


def normalize_route(value: str) -> str:
    raw = str(value or "").strip().replace("\\", "/")
    if not raw:
        raise ValueError("route is required")
    if not route_parts(raw):
        raise ValueError("unsafe route")
    path = PurePosixPath(raw)
    if path.is_absolute():
        raise ValueError("absolute routes are not allowed")
    parts = [part for part in path.parts if part not in ("", ".")]
    if not parts or any(part == ".." for part in parts):
        raise ValueError("unsafe route")
    if any("\x00" in part for part in parts):
        raise ValueError("NUL byte in route")
    return "/".join(parts)


def normalize_person_ref(value: Optional[str]) -> Optional[str]:
    if value is None:
        return None
    person_ref = str(value).strip()
    if not person_ref:
        return None
    if len(person_ref) > 128:
        raise ValueError("person_ref is too long")
    if any(ch in person_ref for ch in ("/", "\\", "\x00")):
        raise ValueError("unsafe person_ref")
    return person_ref


class IngestReview:
    """Append-only human review ledger for staged ingest artifacts.

    Classification output remains immutable. Review decisions supply an effective
    route/person override and readiness state without opening a downstream DB.
    """

    def __init__(self, store: IngestStore, *, reconcile_existing: bool = True):
        self.store = store
        self.reconcile_existing = bool(reconcile_existing)
        self.initialize()

    def initialize(self) -> None:
        with self.store.connect() as c:
            c.executescript(
                """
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
                """
            )
        if self.reconcile_existing:
            self.store.reconcile_all_jobs()

    @staticmethod
    def _row(row: Any) -> Optional[dict[str, Any]]:
        return dict(row) if row is not None else None

    def _latest_decision(self, c: Any, artifact_id: str) -> Optional[dict[str, Any]]:
        row = c.execute(
            """
            SELECT * FROM artifact_decisions
            WHERE artifact_id=?
            ORDER BY seq DESC
            LIMIT 1
            """,
            (artifact_id,),
        ).fetchone()
        return self._row(row)

    @staticmethod
    def _primary_person(people: list[dict[str, Any]]) -> Optional[str]:
        subjects = sorted({
            str(item.get("person_ref") or "").strip()
            for item in people
            if str(item.get("relationship_role") or "").lower() == "subject"
            and str(item.get("person_ref") or "").strip()
        })
        return subjects[0] if len(subjects) == 1 else None

    def get_artifact(self, artifact_id: str) -> Optional[dict[str, Any]]:
        with self.store.connect() as c:
            c.execute("BEGIN")
            row = c.execute("SELECT * FROM artifacts WHERE id=?", (artifact_id,)).fetchone()
            if row is None:
                return None
            artifact = self.store._row(row)
            latest = self._latest_decision(c, artifact_id)
            artifact["duplicate_review_context"] = duplicate_review_context(c, artifact_id)
            artifact["review_revision"] = revision_for(c, artifact_id)
        people = self.store.artifact_people(artifact_id)
        artifact["latest_decision"] = latest
        artifact["people"] = people
        artifact["people_revisions"] = self.store.artifact_people_revisions(artifact_id, limit=25)
        artifact["related_person_refs"] = sorted({
            str(item.get("person_ref") or "").strip()
            for item in people
            if str(item.get("person_ref") or "").strip()
        })
        artifact["classification_domain"] = artifact.get("domain")
        artifact["classification_artifact_type"] = artifact.get("artifact_type")
        artifact["classification_person_ref"] = artifact.get("person_ref")
        artifact["effective_route"] = (
            latest.get("route") if latest and latest.get("route") else artifact["proposed_route"]
        )
        if decision_person_is_authoritative(latest):
            artifact["effective_person_ref"] = latest.get("person_ref")
        else:
            artifact["effective_person_ref"] = (
                (latest.get("person_ref") if latest else None)
                or artifact.get("person_ref")
                or self._primary_person(people)
            )
        artifact["effective_domain"] = effective_domain_for_route(
            artifact["effective_route"],
            str(artifact.get("domain") or "unclassified"),
        )
        metadata = (
            artifact.get("metadata")
            if isinstance(artifact.get("metadata"), dict)
            else {}
        )
        owner_review = (
            metadata.get("owner_review")
            if isinstance(metadata.get("owner_review"), dict)
            else {}
        )
        type_override = str(
            owner_review.get("artifact_type_override") or ""
        ).strip()
        artifact["effective_artifact_type"] = (
            type_override
            or artifact_type_for_domain(
                artifact["effective_domain"],
                str(artifact.get("artifact_type") or "unknown_artifact"),
            )
        )
        artifact["artifact_type_override"] = type_override or None
        artifact["workflow"] = self.store.workflow_for_artifact(
            artifact_id
        )
        artifact["authoritative_write_performed"] = False
        return artifact

    def enrich_job(self, job: dict[str, Any]) -> dict[str, Any]:
        enriched = dict(job or {})
        artifacts = []
        for raw in job.get("artifacts") or []:
            if not isinstance(raw, dict):
                continue
            artifact_id = str(raw.get("id") or "").strip()
            item = self.get_artifact(artifact_id) if artifact_id else None
            artifacts.append(item or dict(raw))
        enriched["artifacts"] = artifacts
        return enriched

    @staticmethod
    def _validate_owner_route(c, route):
        # Reuse the existing persisted adapter registry, if initialized.
        prefixes = []
        if c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='adapter_registry'").fetchone():
            for row in c.execute("SELECT route_prefixes_json FROM adapter_registry WHERE enabled=1"):
                try:
                    decoded = json.loads(row[0])
                except (ValueError, TypeError):
                    continue
                if isinstance(decoded, list):
                    prefixes.extend(value for value in decoded if isinstance(value, str))
        validate_owner_route(route, prefixes)

    def decide_destination(
        self,
        artifact_id: str,
        *,
        destination: str,
        person_ref: Optional[str] = None,
        actor: str = "operator",
        note: str = "",
        expected_revision=None,
        idempotency_key=None,
    ) -> dict[str, Any]:
        return self.decide(
            artifact_id,
            action="REROUTE",
            route=route_for_destination(destination, person_ref),
            person_ref=person_ref,
            actor=actor,
            note=note,
            expected_revision=expected_revision,
            idempotency_key=idempotency_key,
        )

    def batch_preview(self, job_id, items):
        with self.store.connect() as c:
            c.execute("BEGIN")
            return preview(c, job_id, items)

    def batch_commit(self, job_id, items):
        # Authentication and scope must be enforced by the caller before entry.
        validated = batch_items(items, commit=True)
        results = []
        for item in validated:
            try:
                decision = self.decide(item["artifact_id"], action=item["action"],
                    actor="owner-batch-review", expected_revision=item["expected_revision"],
                    idempotency_key=item["idempotency_key"], batch_job_id=job_id)
                results.append({"artifact_id": item["artifact_id"], "ok": True, "decision": decision})
            except (KeyError, ValueError) as exc:
                results.append({"artifact_id": item["artifact_id"], "ok": False,
                                "error": str(exc)})
        return {"schema": "MSC-INGEST-BATCH-RESULT-1.0", "job_id": job_id,
                "items": results, "succeeded": sum(item["ok"] for item in results),
                "failed": sum(not item["ok"] for item in results),
                "atomic_per_item": True, "direct_handoff_performed": False}

    def review_queue(self, job_id, *, limit=50, cursor=None, filters=None, detail=False):
        with self.store.connect() as c:
            c.execute("BEGIN")
            return queue_page(c, job_id, limit=limit, cursor=cursor, filters=filters, detail=detail)

    def export_review_queue(self, job_id):
        with self.store.connect() as c:
            c.execute("BEGIN")
            return aggregate_export(c, job_id)

    def notify_review(self, job_id, artifact_id):
        with self.store.connect() as c:
            c.execute("BEGIN IMMEDIATE")
            result = record_notification(c, job_id, artifact_id)
            if result["created"]:
                c.execute("INSERT INTO audit_events(job_id,artifact_id,event_type,detail_json,created_at) VALUES(?,?,?,?,?)",
                    (job_id,artifact_id,"ARTIFACT_REVIEW_NOTIFICATION",json.dumps({
                        "schema":AUDIT_SCHEMA,"actor":"owner-scoped-review","action":"NOTIFY",
                        "outcome":"recorded","review_revision":revision_for(c,artifact_id),
                        "notification_id":result["notification_id"]}),utc_now()))
            return result

    def set_review_priority(self, job_id, artifact_id, *, priority, expected_revision):
        if type(priority) is not int or not 0 <= priority <= 3:
            raise ValueError("priority must be an integer 0–3")
        with self.store.connect() as c:
            c.execute("BEGIN IMMEDIATE")
            row = c.execute("SELECT status,disposition FROM artifacts WHERE id=? AND job_id=?", (artifact_id,job_id)).fetchone()
            if row is None:
                raise KeyError("artifact_not_found")
            check_revision(expected_revision, revision_for(c, artifact_id))
            if row["status"] != "STAGED" or row["disposition"] not in {"REVIEW_REQUIRED", "QUARANTINE"}:
                raise ValueError("not_active_review")
            prior = c.execute("SELECT priority FROM ingest_review_priority WHERE artifact_id=?", (artifact_id,)).fetchone()
            if (prior[0] if prior else 0) != priority:
                now = utc_now()
                c.execute("""INSERT INTO ingest_review_priority VALUES(?,?,?)
                    ON CONFLICT(artifact_id) DO UPDATE SET priority=excluded.priority,updated_at=excluded.updated_at""",
                    (artifact_id,priority,now))
                c.execute("""INSERT INTO ingest_review_revision VALUES(?,1)
                    ON CONFLICT(artifact_id) DO UPDATE SET revision=revision+1""", (artifact_id,))
                c.execute("INSERT INTO audit_events(job_id,artifact_id,event_type,detail_json,created_at) VALUES(?,?,?,?,?)",
                    (job_id,artifact_id,"ARTIFACT_REVIEW_PRIORITY",json.dumps({"schema":AUDIT_SCHEMA,"actor":"owner-scoped-review","action":"PRIORITY","outcome":"committed","priority":priority,"review_revision":revision_for(c,artifact_id)}),now))
            return {"artifact_id":artifact_id,"priority":priority,"review_revision":revision_for(c,artifact_id),
                    "disposition":row["disposition"],"authorization_changed":False}

    def _guided_route(self, c, row, destination, person_ref, *, recovery=False):
        destination = str(destination or "").strip().lower()
        route = route_for_destination(destination, person_ref)
        self._validate_owner_route(c, route)
        contract = _ROUTING_DESTINATIONS[destination]
        if person_ref and not contract["person_scoped"]:
            raise ValueError("destination is not person scoped")
        # Calibration cannot escape its candidate lane. Other detected
        # protected evidence requires the owner's individual decision.
        try:
            metadata = json.loads(row["metadata_json"] or "{}")
        except (TypeError, ValueError):
            metadata = {}
        trace = metadata.get("route_trace") if isinstance(metadata,dict) else None
        observed = trace.get("observed_domain_codes") if isinstance(trace,dict) else None
        if (row["domain"] == "calibration" or (isinstance(observed,list) and "calibration" in observed)) and destination != "calibration":
            raise ValueError("calibration candidates must remain in calibration review")
        if recovery:
            protected={"financial","medical","calendar","relational","multimodal"}
            detected=({row["domain"]} | set(x for x in (observed if isinstance(observed,list) else []) if isinstance(x,str))) & protected
            if detected and detected!={destination}:
                raise ValueError("protected_candidate_route_requires_individual_review")
        if recovery:
            if row["status"]!="APPROVED":
                raise ValueError("approved_failed_delivery_required")
            if c.execute("SELECT 1 FROM ingest_operator_hold WHERE artifact_id=?",(row["id"],)).fetchone():
                raise ValueError("operator_recovery_hold")
            if c.execute("SELECT 1 FROM ingest_source_integrity_hold WHERE artifact_id=?",(row["id"],)).fetchone():
                raise ValueError("source_integrity_recovery_required")
            parent=c.execute("SELECT status FROM jobs WHERE id=?",(row["job_id"],)).fetchone()
            if not parent or parent[0] in {"FAILED","PROCESSING","REJECTED","SUPERSEDED"}:
                raise ValueError("source_not_ready")
            latest=self._latest_decision(c,row["id"])
            if not latest or latest["action"]!="APPROVE" or normalize_route(latest["route"])==normalize_route(route):
                raise ValueError("different_approved_route_required")
            # Only failures known not to have delivered may change destination.
            if not c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='ingest_delivery_operation'").fetchone():
                raise ValueError("delivery_recovery_unavailable")
            op=c.execute("SELECT state,reason_code FROM ingest_delivery_operation WHERE artifact_id=? AND decision_id=?",(row["id"],latest["decision_id"])).fetchone()
            if not op or op["state"] not in {"retry_wait","held","exhausted"} or op["reason_code"] not in {"connect_timeout","connect_refused","dns_unavailable","unauthorized","invalid_request","http_429"}:
                raise ValueError("delivery_outcome_requires_reconciliation")
            if c.execute("""SELECT 1 FROM ingest_delivery_operation WHERE artifact_id=? AND
                (state IN ('in_flight','uncertain','delivered') OR reason_code='remote_same_key_retry_safe'
                 OR EXISTS(SELECT 1 FROM ingest_delivery_operation_event e WHERE e.operation_key=ingest_delivery_operation.operation_key
                           AND e.reason_code='remote_same_key_retry_safe')) LIMIT 1""",(row["id"],)).fetchone():
                raise ValueError("prior_delivery_requires_reconciliation")
        elif row["status"] != "STAGED" or row["disposition"] not in {"REVIEW_REQUIRED","QUARANTINE"}:
            raise ValueError("not_active_review")
        return route, contract

    def guided_reroute_preview(self, job_id, artifact_id, destination, person_ref=None, *, recovery=False):
        with self.store.connect() as c:
            c.execute("BEGIN")
            row = c.execute("SELECT * FROM artifacts WHERE id=? AND job_id=?", (artifact_id,job_id)).fetchone()
            if row is None:
                raise KeyError("artifact_not_found")
            route, contract = self._guided_route(c,row,destination,person_ref,recovery=recovery)
            latest=self._latest_decision(c,artifact_id)
            return {"schema":"MSC-INGEST-GUIDED-REROUTE-1.0","artifact_id":artifact_id,
                    "current_route":latest["route"] if latest else row["proposed_route"],
                    "recovery":recovery,
                    "destination":destination,"proposed_route":route,"constraints":dict(contract),
                    "expected_revision":revision_for(c,artifact_id),"person_assignment_required":bool(contract["person_scoped"] and not person_ref),
                    "resulting_disposition": "QUARANTINE" if row["disposition"] == "QUARANTINE" else "REVIEW_REQUIRED",
                    "writes_performed":False,"approval_granted":False}

    def guided_reroute(self, job_id, artifact_id, destination, person_ref, *, expected_revision, idempotency_key, note, recovery=False):
        # Guided destination selection is explicit: an omitted person means
        # unassigned, not reuse of a previous classifier or owner association.
        return self.decide(artifact_id,action="REROUTE",route=route_for_destination(destination,person_ref),
            person_ref=person_ref if person_ref is not None else "",actor="owner-scoped-review",note=note,
            expected_revision=expected_revision,idempotency_key=idempotency_key,
            scoped_job_id=job_id,guided_destination=destination,recovery_reroute=recovery)

    def reconsider(self, job_id, artifact_id, *, expected_revision, idempotency_key, note):
        if not isinstance(note,str) or not note.strip():
            raise ValueError("reconsideration reason required")
        return self.decide(artifact_id,action="RECONSIDER",actor="owner-scoped-review",note=note,
            expected_revision=expected_revision,idempotency_key=idempotency_key,scoped_job_id=job_id)

    def list_decisions(self, artifact_id: str, *, limit: int = 100) -> list[dict[str, Any]]:
        limit = max(1, min(int(limit), 500))
        with self.store.connect() as c:
            rows = c.execute(
                """
                SELECT * FROM artifact_decisions
                WHERE artifact_id=?
                ORDER BY seq DESC
                LIMIT ?
                """,
                (artifact_id, limit),
            ).fetchall()
        return [dict(row) for row in rows]

    def decide(
        self,
        artifact_id: str,
        *,
        action: str,
        route: Optional[str] = None,
        person_ref: Optional[str] = None,
        actor: str = "operator",
        note: str = "",
        expected_revision=None,
        idempotency_key=None,
        batch_job_id=None,
        scoped_job_id=None,
        guided_destination=None,
        recovery_reroute=False,
        recovery_dismiss=False,
    ) -> dict[str, Any]:
        action = str(action or "").strip().upper()
        if action not in _ALLOWED_ACTIONS and not (action == "RECONSIDER" and scoped_job_id is not None):
            raise ValueError(f"unsupported action: {action}")

        actor = str(actor or "operator").strip()[:128] or "operator"
        note = str(note or "")[:4000]
        requested_person = normalize_person_ref(person_ref)
        now = utc_now()
        decision_id = "dec_" + uuid.uuid4().hex
        fingerprint = None
        if idempotency_key is not None:
            validate_request_key(idempotency_key)
            payload = {"action": action, "route": route,
                "person_ref": requested_person, "person_ref_supplied": person_ref is not None,
                "actor": actor, "note": note,
                "expected_revision": expected_revision, "batch_job_id": batch_job_id}
            # Retain the previous fingerprint for existing unscoped requests.
            if scoped_job_id is not None or guided_destination is not None:
                payload.update(scoped_job_id=scoped_job_id, guided_destination=guided_destination)
            if recovery_reroute:
                payload["recovery_reroute"]=True
            if recovery_dismiss:
                payload["recovery_dismiss"]=True
            fingerprint = request_fingerprint(payload)
        if (batch_job_id is not None or scoped_job_id is not None) and (idempotency_key is None or expected_revision is None):
            raise ValueError("scoped decision requires revision and idempotency key")

        with self.store.connect() as c:
            # Acquire the write lock before reading revision, state or request receipt.
            c.execute("BEGIN IMMEDIATE")
            artifact_row = c.execute(
                "SELECT * FROM artifacts WHERE id=?", (artifact_id,)
            ).fetchone()
            if artifact_row is None:
                raise KeyError("artifact_not_found")

            artifact = self.store._row(artifact_row)
            if ((batch_job_id is not None and artifact["job_id"] != batch_job_id)
                    or (scoped_job_id is not None and artifact["job_id"] != scoped_job_id)):
                raise KeyError("artifact_not_found")
            if idempotency_key is not None:
                prior = c.execute("SELECT payload_sha256,result_json FROM ingest_review_request WHERE artifact_id=? AND request_key=?",
                                  (artifact_id, idempotency_key)).fetchone()
                if prior:
                    if prior[0] != fingerprint:
                        raise ValueError("idempotency_key_conflict")
                    return {**json.loads(prior[1]), "idempotent_replay": True}
            if expected_revision is not None:
                check_revision(expected_revision, revision_for(c, artifact_id))
            if recovery_dismiss:
                if action!="REJECT" or scoped_job_id is None:
                    raise ValueError("scoped_recovery_dismiss_required")
                workflow=c.execute("SELECT work_state FROM artifact_workflow WHERE artifact_id=?",(artifact_id,)).fetchone()
                if not workflow or workflow[0] not in {"blocked","dead_letter","review"}:
                    raise ValueError("blocked_workflow_required")
                if c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='ingest_delivery_operation'").fetchone():
                    if c.execute("SELECT 1 FROM ingest_delivery_operation WHERE artifact_id=? AND state='in_flight'",(artifact_id,)).fetchone():
                        raise ValueError("in_flight_delivery_requires_reconciliation")
            if action in {"APPROVE","REROUTE"}:
                if c.execute("SELECT 1 FROM ingest_operator_hold WHERE artifact_id=?",(artifact_id,)).fetchone():
                    raise ValueError("operator_recovery_hold")
                integrity=c.execute("SELECT 1 FROM ingest_source_integrity_hold WHERE artifact_id=?",(artifact_id,)).fetchone()
                if integrity:
                    raise ValueError("source_integrity_recovery_required")
                parent=c.execute("SELECT status FROM jobs WHERE id=?",(artifact["job_id"],)).fetchone()
                if parent and parent[0] in {"FAILED","PROCESSING"}:
                    raise ValueError("failed_source_recovery_required")
            if batch_job_id is not None:
                excluded = batch_exclusion(c, artifact_row, action, batch_job_id)
                if excluded:
                    raise ValueError(excluded)
            if actor == "msc-auto-router" and (action != "APPROVE" or artifact["status"] != "STAGED"
                    or artifact["disposition"] != "AUTO_STAGE" or route is not None or person_ref is not None):
                raise ValueError("automatic review eligibility changed")
            latest = self._latest_decision(c, artifact_id)

            current_route = (
                latest.get("route")
                if latest and latest.get("route")
                else artifact["proposed_route"]
            )
            current_people = [dict(row) for row in c.execute(
                "SELECT person_ref,relationship_role FROM artifact_people WHERE artifact_id=?", (artifact_id,))]
            if decision_person_is_authoritative(latest):
                current_person = latest.get("person_ref")
            else:
                current_person = (
                    (latest.get("person_ref") if latest else None)
                    or artifact.get("person_ref")
                    or self._primary_person(current_people)
                )

            if artifact["status"] == "REJECTED" and action != "RECONSIDER":
                raise ValueError("rejected artifacts require explicit authorized reconsideration")
            if guided_destination is not None:
                checked_route, _ = self._guided_route(c, artifact_row, guided_destination, person_ref,recovery=recovery_reroute)
                if checked_route != route:
                    raise ValueError("guided route changed")
            if artifact["status"] == "SUPERSEDED":
                raise ValueError(
                    "superseded artifacts are terminal; review the trusted replacement artifact instead"
                )
            if action == "RECONSIDER":
                if artifact["status"] != "REJECTED" or not latest or latest["action"] != "REJECT":
                    raise ValueError("only a rejected artifact with recorded rejection can be reconsidered")
                effective_route = normalize_route(current_route)
                effective_person = current_person
                # Conservatively recover to quarantine. No former decision or
                # historical classification can grant automatic eligibility.
                new_status, new_disposition = "STAGED", "QUARANTINE"
            elif action == "REROUTE":
                effective_route = normalize_route(route or "")
                self._validate_owner_route(c, effective_route)
                effective_person = (
                    None
                    if not route_is_person_scoped(effective_route)
                    else requested_person
                    if person_ref is not None
                    else current_person
                )
                new_status = "STAGED"
                new_disposition = ("QUARANTINE" if guided_destination is not None and artifact["disposition"] == "QUARANTINE"
                                   else "REVIEW_REQUIRED")
            elif action == "APPROVE":
                effective_route = normalize_route(route or current_route)
                self._validate_owner_route(c, effective_route)
                if person_ref is not None:
                    effective_person = (
                        requested_person
                        if route_is_person_scoped(effective_route)
                        else None
                    )
                elif route is not None and not route_is_person_scoped(
                    effective_route
                ):
                    # An explicit approve+reroute to a non-person destination
                    # intentionally clears person scope. A plain approval of the
                    # classifier's existing route must preserve its current
                    # person context instead of erasing provenance metadata.
                    effective_person = None
                else:
                    effective_person = current_person
                new_status = "APPROVED"
                new_disposition = "APPROVED_FOR_DOWNSTREAM_IMPORT"
            else:
                effective_route = normalize_route(current_route)
                effective_person = current_person
                new_status = "REJECTED"
                new_disposition = "REJECTED"

            c.execute(
                """
                INSERT INTO artifact_decisions(
                    decision_id, job_id, artifact_id, action, route,
                    person_ref, actor, note, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    decision_id,
                    artifact["job_id"],
                    artifact_id,
                    action,
                    effective_route,
                    effective_person,
                    actor,
                    note,
                    now,
                ),
            )
            c.execute(
                """
                UPDATE artifacts
                SET status=?, disposition=?, updated_at=?
                WHERE id=?
                """,
                (new_status, new_disposition, now, artifact_id),
            )
            c.execute(
                "UPDATE jobs SET updated_at=? WHERE id=?",
                (now, artifact["job_id"]),
            )

            detail = {
                "decision_id": decision_id, "action": action,
                "effective_route": effective_route, "effective_person_ref": effective_person,
                "actor": actor, "note": note, "authoritative_write_performed": False,
                "schema": AUDIT_SCHEMA, "outcome": "committed",
                "review_revision": revision_for(c, artifact_id),
                "prior_status": artifact["status"], "prior_disposition": artifact["disposition"],
                "resulting_status": new_status, "resulting_disposition": new_disposition,
            }
            if recovery_dismiss:
                detail["recovery_dismiss"]=True
                detail["source_deleted"]=False
                c.execute("""UPDATE artifact_workflow SET stage='retired',work_state='retired',
                    retired_at=?,updated_at=? WHERE artifact_id=?""",(now,now,artifact_id))
            if action == "RECONSIDER":
                detail["prior_rejection_decision_id"] = latest["decision_id"]
            if recovery_reroute:
                detail["prior_approval_decision_id"]=latest["decision_id"]
                detail["recovery_reroute"]=True
                detail["approval_granted"]=False
                c.execute("UPDATE ingest_delivery_operation SET state='held',reason_code='owner_rerouted' WHERE artifact_id=? AND decision_id=?",
                    (artifact_id,latest["decision_id"]))
            result = {**detail, "artifact_id": artifact_id, "job_id": artifact["job_id"],
                      "status": new_status, "disposition": new_disposition, "created_at": now,
                      "review_revision": revision_for(c, artifact_id), "idempotent_replay": False}
            c.execute("""INSERT INTO audit_events(job_id,artifact_id,event_type,detail_json,created_at)
                VALUES(?,?,?,?,?)""", (artifact["job_id"], artifact_id, "ARTIFACT_REVIEW_DECISION",
                                       json.dumps(detail, sort_keys=True), now))
            # Persist projection intent with the decision; retries never reset its budget.
            c.execute("""INSERT INTO projection_outbox(
                job_id,generation,reason,status,attempts,max_attempts,next_attempt_at,last_error,created_at,updated_at,delivered_at)
                VALUES(?,1,'owner ingest review decision','pending',0,12,?,'',?,?,NULL)
                ON CONFLICT(job_id) DO UPDATE SET generation=projection_outbox.generation+1,
                reason=excluded.reason,status='pending',
                attempts=CASE WHEN projection_outbox.status='pending' THEN projection_outbox.attempts ELSE 0 END,
                max_attempts=CASE WHEN projection_outbox.status='pending' THEN projection_outbox.max_attempts ELSE excluded.max_attempts END,
                next_attempt_at=CASE WHEN projection_outbox.status='pending' THEN projection_outbox.next_attempt_at ELSE excluded.next_attempt_at END,
                last_error=CASE WHEN projection_outbox.status='pending' THEN projection_outbox.last_error ELSE '' END,
                updated_at=excluded.updated_at,delivered_at=NULL
                WHERE projection_outbox.status IN ('pending','delivered')
                """, (artifact["job_id"], now, now, now))
            generation = c.execute("SELECT generation FROM projection_outbox WHERE job_id=?",
                                   (artifact["job_id"],)).fetchone()[0]
            c.execute("""INSERT INTO audit_events(job_id,artifact_id,event_type,detail_json,created_at)
                VALUES(?,?,?,?,?)""", (artifact["job_id"], None, "MASTER_PROJECTION_QUEUED",
                json.dumps({"reason": "owner ingest review decision", "generation": generation}, sort_keys=True), now))
            if idempotency_key is not None:
                c.execute("INSERT INTO ingest_review_request VALUES(?,?,?,?)",
                          (artifact_id, idempotency_key, fingerprint, json.dumps(result, sort_keys=True)))
        self.store.reconcile_job(artifact["job_id"])
        return result

    def _promotion_envelope_from_row(
        self,
        c: Any,
        row: Any,
    ) -> Optional[dict[str, Any]]:
        raw = dict(row)
        latest = self._latest_decision(c, raw["id"])
        if not latest or latest.get("action") != "APPROVE":
            return None
        people = self.store.artifact_people(raw["id"])
        metadata = self.store._row(row).get("metadata", {})
        related = sorted({
            str(item.get("person_ref") or "").strip()
            for item in people
            if str(item.get("person_ref") or "").strip()
        })
        metadata = dict(metadata) if isinstance(metadata, dict) else {}
        metadata["related_person_refs"] = related
        metadata["artifact_people"] = people
        if decision_person_is_authoritative(latest):
            effective_person = latest.get("person_ref")
        else:
            effective_person = (
                latest.get("person_ref")
                or raw.get("person_ref")
                or self._primary_person(people)
            )
        effective_domain = effective_domain_for_route(
            latest.get("route"),
            str(raw.get("domain") or "unclassified"),
        )
        effective_artifact_type = artifact_type_for_domain(
            effective_domain,
            str(raw.get("artifact_type") or "unknown_artifact"),
        )
        return {
            "schema": "MSC-INGEST-PROMOTION-ENVELOPE-1.0",
            "mode": "HANDOFF_ONLY",
            "job_id": raw["job_id"],
            "artifact_id": raw["id"],
            "source": {
                "name": raw["source_name"],
                "sha256": raw["source_sha256"],
                "project": raw["source_project"],
            },
            "artifact": {
                "relative_path": raw["relative_path"],
                "sha256": raw["sha256"],
                "size_bytes": raw["size_bytes"],
                "staged_path": raw["staged_path"],
                "domain": effective_domain,
                "artifact_type": effective_artifact_type,
                "classification_domain": raw["domain"],
                "classification_artifact_type": raw["artifact_type"],
                "classification_person_ref": raw["person_ref"],
                "classification_route": raw["proposed_route"],
                "confidence": raw["confidence"],
                "people": people,
                "metadata": metadata,
            },
            "approval": {
                "decision_id": latest["decision_id"],
                "actor": latest["actor"],
                "approved_at": latest["created_at"],
                "effective_route": latest["route"],
                "effective_person_ref": effective_person,
            },
            "authoritative_write_performed": False,
        }

    def promotion_for_artifact(
        self,
        artifact_id: str,
    ) -> Optional[dict[str, Any]]:
        artifact_id = str(artifact_id or "").strip()
        if not artifact_id:
            return None
        with self.store.connect() as c:
            row = c.execute(
                """
                SELECT
                    a.*,
                    j.source_name,
                    j.source_sha256,
                    j.source_project
                FROM artifacts a
                JOIN jobs j ON j.id = a.job_id
                WHERE a.id=? AND a.status='APPROVED' AND j.status NOT IN ('FAILED','PROCESSING')
                  AND NOT EXISTS (SELECT 1 FROM ingest_source_integrity_hold h WHERE h.artifact_id=a.id)
                  AND NOT EXISTS (SELECT 1 FROM ingest_operator_hold h WHERE h.artifact_id=a.id)
                """,
                (artifact_id,),
            ).fetchone()
            if row is None:
                return None
            return self._promotion_envelope_from_row(c, row)

    def ready_for_promotion(
        self,
        *,
        limit: int = 100,
        offset: int = 0,
    ) -> list[dict[str, Any]]:
        """Return immutable handoff envelopes; this method performs no import."""
        limit = max(1, min(int(limit), 500))
        offset = max(0, int(offset))
        with self.store.connect() as c:
            rows = c.execute(
                """
                SELECT
                    a.*,
                    j.source_name,
                    j.source_sha256,
                    j.source_project
                FROM artifacts a
                JOIN jobs j ON j.id = a.job_id
                WHERE a.status='APPROVED' AND j.status NOT IN ('FAILED','PROCESSING')
                  AND NOT EXISTS (SELECT 1 FROM ingest_source_integrity_hold h WHERE h.artifact_id=a.id)
                  AND NOT EXISTS (SELECT 1 FROM ingest_operator_hold h WHERE h.artifact_id=a.id)
                  AND (
                      SELECT d.action
                      FROM artifact_decisions d
                      WHERE d.artifact_id=a.id
                      ORDER BY d.seq DESC
                      LIMIT 1
                  )='APPROVE'
                ORDER BY a.updated_at, a.id
                LIMIT ? OFFSET ?
                """,
                (limit, offset),
            ).fetchall()
            envelopes = [
                envelope
                for row in rows
                if (envelope := self._promotion_envelope_from_row(c, row))
                is not None
            ]
        return envelopes
