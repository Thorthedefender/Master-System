"""CAP-010 source-preserving packet shorthand.

This is a guarded intake and review queue, not an event decoder or a wall
writer. Exact text is stored without normalization. Upstream image/document
artifacts can be referenced only after native source provenance is complete.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import sqlite3
import uuid
from typing import Any

SCHEMA = "MSC-PACKET-AUTO-INGEST-SHORTHAND-1.0"
CAPABILITY = "CAP-010"
COMMANDS = frozenset(("ingest packet", "ingest this packet", "packet submitted"))
MAX_TEXT_BYTES = 65536
MAX_CANDIDATES = 200


def _id(value: Any, name: str) -> str:
    if (not isinstance(value, str) or not value or len(value) > 128
            or value != value.strip()
            or any(ch.isspace() or ord(ch) < 32 for ch in value)):
        raise ValueError("bounded explicit " + name + " required")
    return value


class PacketAutoIngestShorthand:
    def __init__(self, store: Any, projections: Any) -> None:
        self.store = store
        self.projections = projections
        with self.store.connect() as c:
            c.execute("""
                CREATE TABLE IF NOT EXISTS cap010_packet_intakes (
                    intake_id TEXT PRIMARY KEY,
                    relation_id TEXT NOT NULL,
                    request_id TEXT NOT NULL,
                    source_kind TEXT NOT NULL,
                    raw_text TEXT,
                    content_sha256 TEXT NOT NULL,
                    artifact_id TEXT UNIQUE,
                    job_id TEXT,
                    candidate_id TEXT,
                    source_status TEXT NOT NULL,
                    captured_at TEXT NOT NULL,
                    UNIQUE(relation_id,request_id)
                )
            """)
            c.execute("""
                CREATE INDEX IF NOT EXISTS idx_cap010_source
                ON cap010_packet_intakes(relation_id,source_kind,content_sha256)
            """)

    @staticmethod
    def _result(row: dict[str, Any], *, repeat: bool = False,
                duplicate_source: bool = False) -> dict[str, Any]:
        return {
            "ok": True,
            "schema": SCHEMA,
            "source_capability": CAPABILITY,
            "audit_unit": "LT-AUDIT-MIG-010",
            "status": ("DUPLICATE_SOURCE_NO_NEW_CREDIT" if duplicate_source
                       else "PACKET_INTAKE_STAGED_REVIEW_REQUIRED"),
            "relation_id": row["relation_id"],
            "relation_is_verified_actor_attribution": False,
            "request_id": row["request_id"],
            "intake_id": row["intake_id"],
            "source_kind": row["source_kind"],
            "content_sha256": row["content_sha256"],
            "artifact_id": row.get("artifact_id"),
            "job_id": row.get("job_id"),
            "candidate_id": row.get("candidate_id"),
            "source_status": row["source_status"],
            "deduplicated": repeat or duplicate_source,
            "new_evidence_credit_awarded": False,
            "raw_source_echoed": False,
            "exact_text_archived": row["source_kind"] == "exact_text",
            "upstream_artifact_core_provenance_verified":
                row["source_kind"] == "captured_artifact",
            "native_decoder_executed": False,
            "person_channel_reply_target_verified": False,
            "native_event_ledger_written": False,
            "cursor_advanced": False,
            "downstream_engine_executed": False,
            "wall_or_consent_mutated": False,
            "owner_review_required": True,
            "source_project_parity_verified": False,
            "acceptance_verified": False,
        }

    def execute(self, *, command: str, relation_id: str,
                request_id: str, source_kind: str, confirmed: bool,
                raw_text: str | None = None, artifact_id: str | None = None,
                job_id: str | None = None) -> dict[str, Any]:
        if (not isinstance(command, str) or len(command) > 120
                or " ".join(command.strip().casefold().split()).rstrip(".!")
                   not in COMMANDS):
            raise ValueError("unsupported CAP-010 packet command")
        if type(confirmed) is not bool or not confirmed:
            raise PermissionError("explicit intake acknowledgement required")
        relation_id = _id(relation_id, "relation_id")
        request_id = _id(request_id, "request_id")
        if source_kind == "exact_text":
            if artifact_id is not None or job_id is not None:
                raise ValueError("text intake cannot contain artifact pointers")
            if not isinstance(raw_text, str) or not raw_text:
                raise ValueError("exact raw text required")
            raw_bytes = raw_text.encode("utf-8")
            if len(raw_bytes) > MAX_TEXT_BYTES:
                raise ValueError("packet text exceeds bounded size")
            digest = hashlib.sha256(raw_bytes).hexdigest()
            candidate_id = None
            source_status = "EXACT_TEXT_UNDECODED_OWNER_REVIEW_REQUIRED"
        elif source_kind == "captured_artifact":
            if raw_text is not None:
                raise ValueError("artifact intake cannot include inline text")
            artifact_id = _id(artifact_id, "artifact_id")
            job_id = _id(job_id, "job_id")
            projection = self.projections.artifact_state(artifact_id)
            evidence = projection.get("evidence") if isinstance(projection, dict) else None
            if (not isinstance(evidence, dict)
                    or projection.get("core_projection_complete") is not True
                    or projection.get("retired") is True
                    or evidence.get("artifact_id") != artifact_id
                    or evidence.get("job_id") != job_id
                    or evidence.get("domain") != "relational"):
                raise ValueError("active relational ingest artifact is not verified")
            digest = evidence.get("sha256")
            if (not isinstance(digest, str) or len(digest) != 64
                    or any(c not in "0123456789abcdef" for c in digest.lower())):
                raise ValueError("upstream source hash missing or invalid")
            digest = digest.lower()
            candidates = self.store.list_ingest_candidates_for_job(
                job_id, status="pending", limit=MAX_CANDIDATES + 1)
            if not isinstance(candidates, list) or len(candidates) > MAX_CANDIDATES:
                raise ValueError("unbounded or missing source candidate inventory")
            matching = [
                x for x in candidates if isinstance(x, dict)
                and x.get("artifact_id") == artifact_id
                and x.get("job_id") == job_id
                and x.get("artifact_sha256") == digest
                and x.get("status") == "pending"
                and x.get("source_state") == "active"
                and isinstance(x.get("payload"), dict)
                and x["payload"].get("domain") == "relational"
                and x["payload"].get("owner_review_required") is True
            ]
            if len(matching) != 1 or not matching[0].get("candidate_id"):
                raise ValueError("matching pending relational source candidate required")
            candidate_id = matching[0]["candidate_id"]
            source_status = "CAPTURED_RELATIONAL_CANDIDATE_OWNER_REVIEW_REQUIRED"
        else:
            raise ValueError("source_kind must be exact_text or captured_artifact")

        self.store.get_relation(relation_id)
        with self.store.connect() as c:
            old = c.execute("""
                SELECT * FROM cap010_packet_intakes
                WHERE relation_id=? AND request_id=?
            """, (relation_id, request_id)).fetchone()
            if old is not None:
                row = dict(old)
                if (row["source_kind"] != source_kind
                        or row["content_sha256"] != digest
                        or row["artifact_id"] != artifact_id
                        or row["job_id"] != job_id):
                    raise ValueError("request_id already bound to a different packet")
                return self._result(row, repeat=True)
            duplicate = c.execute("""
                SELECT * FROM cap010_packet_intakes
                WHERE relation_id=? AND source_kind=? AND content_sha256=?
                ORDER BY captured_at,intake_id LIMIT 1
            """, (relation_id, source_kind, digest)).fetchone()
            if duplicate is not None:
                return self._result(dict(duplicate), duplicate_source=True)
            data = {
                "intake_id": "rel-packet-intake-" + uuid.uuid4().hex,
                "relation_id": relation_id, "request_id": request_id,
                "source_kind": source_kind, "raw_text": raw_text,
                "content_sha256": digest, "artifact_id": artifact_id,
                "job_id": job_id, "candidate_id": candidate_id,
                "source_status": source_status,
                "captured_at": dt.datetime.now(dt.timezone.utc).isoformat(),
            }
            columns = (
                "intake_id", "relation_id", "request_id", "source_kind",
                "raw_text", "content_sha256", "artifact_id", "job_id",
                "candidate_id", "source_status", "captured_at",
            )
            try:
                c.execute("""
                    INSERT INTO cap010_packet_intakes(
                        intake_id,relation_id,request_id,source_kind,raw_text,
                        content_sha256,artifact_id,job_id,candidate_id,
                        source_status,captured_at
                    ) VALUES (?,?,?,?,?,?,?,?,?,?,?)
                """, tuple(data[k] for k in columns))
            except sqlite3.IntegrityError as exc:
                raise ValueError("duplicate concurrent packet intake blocked") from exc
        return self._result(data)
