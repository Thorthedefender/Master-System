"""Provenance-first Learning Fabric candidate store for MSC.

The Learning Fabric stores derived observations separately from authoritative
Human Identity, Memory, Medical, or generator state. Model/extractor outputs
remain candidates until explicitly reviewed. Raw source bytes are referenced,
never copied into this database.
"""
from __future__ import annotations

import datetime
import json
import sqlite3
import uuid
from pathlib import Path
from typing import Any

from services.storage.msc_sqlite import durable_connect


DERIVATION_TYPES = {"observed", "extracted", "inferred", "self_supplied", "documented"}
REVIEW_STATES = {"pending", "approved", "rejected", "outdated"}
SOURCE_STATUSES = {"registered", "superseded", "rejected"}
TRAINING_STATES = {"waiting_learning_review", "pending", "approved", "rejected", "blocked"}


def now() -> str:
    return datetime.datetime.now(datetime.timezone.utc).isoformat()


class LearningFabricStore:
    def __init__(self, db_path: Path | str):
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init()

    def connect(self) -> sqlite3.Connection:
        return durable_connect(self.db_path)

    def _init(self) -> None:
        with self.connect() as c:
            c.executescript(
                """
                CREATE TABLE IF NOT EXISTS sources (
                    source_id TEXT PRIMARY KEY,
                    source_kind TEXT NOT NULL,
                    source_ref TEXT NOT NULL,
                    person_id TEXT,
                    modality TEXT NOT NULL,
                    content_sha256 TEXT,
                    authorization_scope TEXT NOT NULL,
                    status TEXT NOT NULL,
                    metadata_json TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    UNIQUE(source_kind, source_ref)
                );
                CREATE TABLE IF NOT EXISTS source_people (
                    source_id TEXT NOT NULL,
                    person_id TEXT NOT NULL,
                    relationship_kind TEXT NOT NULL DEFAULT 'related',
                    created_at TEXT NOT NULL,
                    PRIMARY KEY(source_id, person_id),
                    FOREIGN KEY(source_id) REFERENCES sources(source_id) ON DELETE CASCADE
                );
                CREATE INDEX IF NOT EXISTS idx_learning_source_people_person
                    ON source_people(person_id, source_id);

                CREATE TABLE IF NOT EXISTS observations (
                    observation_id TEXT PRIMARY KEY,
                    source_id TEXT NOT NULL,
                    feature_type TEXT NOT NULL,
                    value_json TEXT NOT NULL,
                    confidence REAL NOT NULL,
                    derivation_type TEXT NOT NULL,
                    extractor TEXT NOT NULL,
                    review_state TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    FOREIGN KEY(source_id) REFERENCES sources(source_id)
                );
                CREATE INDEX IF NOT EXISTS idx_learning_observation_source
                    ON observations(source_id, created_at DESC);
                CREATE INDEX IF NOT EXISTS idx_learning_observation_review
                    ON observations(review_state, created_at DESC);
                CREATE TABLE IF NOT EXISTS observation_candidate_keys (
                    candidate_key TEXT PRIMARY KEY,
                    observation_id TEXT NOT NULL UNIQUE,
                    source_id TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    FOREIGN KEY(observation_id) REFERENCES observations(observation_id) ON DELETE CASCADE,
                    FOREIGN KEY(source_id) REFERENCES sources(source_id) ON DELETE CASCADE
                );
                CREATE INDEX IF NOT EXISTS idx_learning_candidate_source
                    ON observation_candidate_keys(source_id, created_at DESC);
                CREATE TABLE IF NOT EXISTS observation_reviews (
                    review_id TEXT PRIMARY KEY,
                    observation_id TEXT NOT NULL,
                    action TEXT NOT NULL,
                    reviewer TEXT NOT NULL,
                    note TEXT,
                    created_at TEXT NOT NULL,
                    FOREIGN KEY(observation_id) REFERENCES observations(observation_id)
                );
                CREATE INDEX IF NOT EXISTS idx_learning_review_observation
                    ON observation_reviews(observation_id, created_at DESC);

                CREATE TABLE IF NOT EXISTS training_candidates (
                    observation_id TEXT PRIMARY KEY,
                    status TEXT NOT NULL,
                    reason TEXT NOT NULL,
                    metadata_json TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    FOREIGN KEY(observation_id) REFERENCES observations(observation_id) ON DELETE CASCADE
                );
                CREATE INDEX IF NOT EXISTS idx_learning_training_status
                    ON training_candidates(status, updated_at DESC);

                CREATE TABLE IF NOT EXISTS training_candidate_reviews (
                    review_id TEXT PRIMARY KEY,
                    observation_id TEXT NOT NULL,
                    action TEXT NOT NULL,
                    reviewer TEXT NOT NULL,
                    note TEXT,
                    created_at TEXT NOT NULL,
                    FOREIGN KEY(observation_id) REFERENCES training_candidates(observation_id) ON DELETE CASCADE
                );
                CREATE INDEX IF NOT EXISTS idx_learning_training_reviews
                    ON training_candidate_reviews(observation_id, created_at DESC);
                """
            )

    @staticmethod
    def _decode_json(raw: str) -> Any:
        try:
            return json.loads(raw)
        except Exception:
            return raw

    def _source_row(self, row: sqlite3.Row | None) -> dict[str, Any] | None:
        if row is None:
            return None
        item = dict(row)
        item["metadata"] = self._decode_json(item.pop("metadata_json"))
        return item

    def _observation_row(self, row: sqlite3.Row | None) -> dict[str, Any] | None:
        if row is None:
            return None
        item = dict(row)
        item["value"] = self._decode_json(item.pop("value_json"))
        return item

    def register_source(
        self,
        *,
        source_kind: str,
        source_ref: str,
        modality: str,
        person_id: str | None = None,
        content_sha256: str | None = None,
        authorization_scope: str = "owner",
        metadata: dict[str, Any] | None = None,
        related_person_ids: list[str] | None = None,
        status: str = "registered",
    ) -> dict[str, Any]:
        source_kind = str(source_kind or "").strip().lower()
        source_ref = str(source_ref or "").strip()
        modality = str(modality or "").strip().lower()
        authorization_scope = str(authorization_scope or "").strip().lower()
        status = str(status or "").strip().lower()
        if not source_kind or not source_ref or not modality:
            raise ValueError("source_kind, source_ref, and modality are required")
        if not authorization_scope:
            raise ValueError("authorization_scope is required")
        if status not in SOURCE_STATUSES:
            raise ValueError("unsupported source status")
        related_people = sorted(set(
            str(value).strip()
            for value in (related_person_ids or [])
            if str(value).strip()
        ))
        if person_id and str(person_id).strip() not in related_people:
            related_people.append(str(person_id).strip())
            related_people.sort()
        ts = now()
        with self.connect() as c:
            existing = c.execute(
                "SELECT * FROM sources WHERE source_kind=? AND source_ref=?",
                (source_kind, source_ref),
            ).fetchone()
            if existing is not None:
                c.execute(
                    """
                    UPDATE sources SET person_id=?, modality=?, content_sha256=?,
                        authorization_scope=?, status=?, metadata_json=?, updated_at=?
                    WHERE source_id=?
                    """,
                    (
                        person_id, modality, content_sha256, authorization_scope, status,
                        json.dumps(metadata or {}, ensure_ascii=False, sort_keys=True),
                        ts, existing["source_id"],
                    ),
                )
                c.execute("DELETE FROM source_people WHERE source_id=?", (existing["source_id"],))
                for related_person_id in related_people:
                    c.execute(
                        "INSERT INTO source_people(source_id,person_id,relationship_kind,created_at) VALUES(?,?,?,?)",
                        (existing["source_id"], related_person_id, "primary" if related_person_id == person_id else "related", ts),
                    )
                row = c.execute("SELECT * FROM sources WHERE source_id=?", (existing["source_id"],)).fetchone()
                item = self._source_row(row) or {}
                item["related_person_ids"] = related_people
                return item
            source_id = f"learn-src-{uuid.uuid4().hex}"
            c.execute(
                """
                INSERT INTO sources(
                    source_id,source_kind,source_ref,person_id,modality,
                    content_sha256,authorization_scope,status,metadata_json,
                    created_at,updated_at
                ) VALUES(?,?,?,?,?,?,?,?,?,?,?)
                """,
                (
                    source_id, source_kind, source_ref, person_id, modality,
                    content_sha256, authorization_scope, status,
                    json.dumps(metadata or {}, ensure_ascii=False, sort_keys=True),
                    ts, ts,
                ),
            )
            for related_person_id in related_people:
                c.execute(
                    "INSERT INTO source_people(source_id,person_id,relationship_kind,created_at) VALUES(?,?,?,?)",
                    (source_id, related_person_id, "primary" if related_person_id == person_id else "related", ts),
                )
            row = c.execute("SELECT * FROM sources WHERE source_id=?", (source_id,)).fetchone()
        item = self._source_row(row) or {}
        item["related_person_ids"] = related_people
        return item

    def set_source_status(
        self,
        source_kind: str,
        source_ref: str,
        status: str,
        *,
        metadata_patch: dict[str, Any] | None = None,
    ) -> dict[str, Any] | None:
        source_kind = str(source_kind or "").strip().lower()
        source_ref = str(source_ref or "").strip()
        status = str(status or "").strip().lower()
        if status not in SOURCE_STATUSES:
            raise ValueError("unsupported source status")
        if not source_kind or not source_ref:
            raise ValueError("source_kind and source_ref are required")
        ts = now()
        with self.connect() as c:
            row = c.execute(
                "SELECT * FROM sources WHERE source_kind=? AND source_ref=?",
                (source_kind, source_ref),
            ).fetchone()
            if row is None:
                return None
            metadata = self._decode_json(row["metadata_json"])
            if not isinstance(metadata, dict):
                metadata = {}
            if metadata_patch:
                metadata.update(metadata_patch)
            c.execute(
                "UPDATE sources SET status=?, metadata_json=?, updated_at=? WHERE source_id=?",
                (
                    status,
                    json.dumps(metadata, ensure_ascii=False, sort_keys=True),
                    ts,
                    row["source_id"],
                ),
            )
            updated = c.execute(
                "SELECT * FROM sources WHERE source_id=?",
                (row["source_id"],),
            ).fetchone()
        item = self._source_row(updated) or {}
        return item

    def add_observation(
        self,
        *,
        source_id: str,
        feature_type: str,
        value: Any,
        confidence: float,
        derivation_type: str,
        extractor: str,
        review_state: str = "pending",
    ) -> dict[str, Any]:
        feature_type = str(feature_type or "").strip()
        derivation_type = str(derivation_type or "").strip().lower()
        extractor = str(extractor or "").strip()
        review_state = str(review_state or "").strip().lower()
        confidence = float(confidence)
        if not feature_type or not extractor:
            raise ValueError("feature_type and extractor are required")
        if derivation_type not in DERIVATION_TYPES:
            raise ValueError("unsupported derivation_type")
        if review_state not in REVIEW_STATES:
            raise ValueError("unsupported review_state")
        if confidence < 0 or confidence > 1:
            raise ValueError("confidence must be between 0 and 1")
        with self.connect() as c:
            source = c.execute(
                "SELECT status FROM sources WHERE source_id=?",
                (source_id,),
            ).fetchone()
            if source is None:
                raise KeyError(source_id)
            if str(source["status"] or "") != "registered":
                raise ValueError("observations require an active registered source")
            observation_id = f"learn-obs-{uuid.uuid4().hex}"
            ts = now()
            c.execute(
                """
                INSERT INTO observations(
                    observation_id,source_id,feature_type,value_json,confidence,
                    derivation_type,extractor,review_state,created_at,updated_at
                ) VALUES(?,?,?,?,?,?,?,?,?,?)
                """,
                (
                    observation_id, source_id, feature_type,
                    json.dumps(value, ensure_ascii=False, sort_keys=True),
                    confidence, derivation_type, extractor, review_state, ts, ts,
                ),
            )
            row = c.execute("SELECT * FROM observations WHERE observation_id=?", (observation_id,)).fetchone()
        return self._observation_row(row) or {}

    def register_candidate_observation(
        self,
        *,
        candidate_key: str,
        source_id: str,
        feature_type: str,
        value: Any,
        confidence: float,
        derivation_type: str,
        extractor: str,
    ) -> dict[str, Any]:
        """Idempotently register a pending derived candidate.

        Re-projecting the same artifact must not duplicate owner-review work.
        Once a candidate exists its review state is never overwritten here.
        """
        candidate_key = str(candidate_key or "").strip()
        feature_type = str(feature_type or "").strip()
        derivation_type = str(derivation_type or "").strip().lower()
        extractor = str(extractor or "").strip()
        confidence = float(confidence)
        if not candidate_key or len(candidate_key) > 500:
            raise ValueError("candidate_key is required and must be <= 500 characters")
        if not feature_type or not extractor:
            raise ValueError("feature_type and extractor are required")
        if derivation_type not in DERIVATION_TYPES:
            raise ValueError("unsupported derivation_type")
        if confidence < 0 or confidence > 1:
            raise ValueError("confidence must be between 0 and 1")

        with self.connect() as c:
            existing = c.execute(
                """
                SELECT o.* FROM observation_candidate_keys k
                JOIN observations o ON o.observation_id=k.observation_id
                WHERE k.candidate_key=?
                """,
                (candidate_key,),
            ).fetchone()
            if existing is not None:
                item = self._observation_row(existing) or {}
                item["candidate_key"] = candidate_key
                item["deduplicated"] = True
                return item

            source = c.execute(
                "SELECT status FROM sources WHERE source_id=?",
                (source_id,),
            ).fetchone()
            if source is None:
                raise KeyError(source_id)
            if str(source["status"] or "") != "registered":
                raise ValueError("observations require an active registered source")

            observation_id = f"learn-obs-{uuid.uuid4().hex}"
            ts = now()
            c.execute(
                """
                INSERT INTO observations(
                    observation_id,source_id,feature_type,value_json,confidence,
                    derivation_type,extractor,review_state,created_at,updated_at
                ) VALUES(?,?,?,?,?,?,?,?,?,?)
                """,
                (
                    observation_id,
                    source_id,
                    feature_type,
                    json.dumps(value, ensure_ascii=False, sort_keys=True),
                    confidence,
                    derivation_type,
                    extractor,
                    "pending",
                    ts,
                    ts,
                ),
            )
            c.execute(
                """
                INSERT INTO observation_candidate_keys(
                    candidate_key,observation_id,source_id,created_at
                ) VALUES(?,?,?,?)
                """,
                (candidate_key, observation_id, source_id, ts),
            )
            row = c.execute(
                "SELECT * FROM observations WHERE observation_id=?",
                (observation_id,),
            ).fetchone()
        item = self._observation_row(row) or {}
        item["candidate_key"] = candidate_key
        item["deduplicated"] = False
        return item

    def register_training_candidate(
        self,
        observation_id: str,
        *,
        reason: str = "owner_reviewed_ingest_candidate",
        metadata: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        observation_id = str(observation_id or "").strip()
        reason = str(reason or "").strip()[:500] or "candidate"
        if not observation_id:
            raise ValueError("observation_id is required")
        ts = now()
        with self.connect() as c:
            observation = c.execute(
                "SELECT review_state FROM observations WHERE observation_id=?",
                (observation_id,),
            ).fetchone()
            if observation is None:
                raise KeyError(observation_id)
            existing = c.execute(
                "SELECT * FROM training_candidates WHERE observation_id=?",
                (observation_id,),
            ).fetchone()
            if existing is not None:
                return self._training_row(existing)
            status = (
                "pending"
                if str(observation["review_state"] or "") == "approved"
                else "waiting_learning_review"
            )
            c.execute(
                """
                INSERT INTO training_candidates(
                    observation_id,status,reason,metadata_json,created_at,updated_at
                ) VALUES(?,?,?,?,?,?)
                """,
                (
                    observation_id,
                    status,
                    reason,
                    json.dumps(metadata or {}, ensure_ascii=False, sort_keys=True),
                    ts,
                    ts,
                ),
            )
            row = c.execute(
                "SELECT * FROM training_candidates WHERE observation_id=?",
                (observation_id,),
            ).fetchone()
        return self._training_row(row)

    def review_training_candidate(
        self,
        observation_id: str,
        action: str,
        reviewer: str,
        note: str = "",
    ) -> dict[str, Any]:
        action = str(action or "").strip().lower()
        reviewer = str(reviewer or "").strip()
        if action not in {"approved", "rejected"}:
            raise ValueError("unsupported training review action")
        if not reviewer:
            raise ValueError("reviewer is required")
        ts = now()
        with self.connect() as c:
            observation = c.execute(
                "SELECT review_state FROM observations WHERE observation_id=?",
                (observation_id,),
            ).fetchone()
            if observation is None:
                raise KeyError(observation_id)
            if str(observation["review_state"] or "") != "approved":
                raise ValueError(
                    "training candidate requires an approved Learning observation"
                )
            candidate = c.execute(
                "SELECT * FROM training_candidates WHERE observation_id=?",
                (observation_id,),
            ).fetchone()
            if candidate is None:
                raise KeyError(observation_id)
            c.execute(
                """
                UPDATE training_candidates
                SET status=?,updated_at=?
                WHERE observation_id=?
                """,
                (action, ts, observation_id),
            )
            c.execute(
                """
                INSERT INTO training_candidate_reviews(
                    review_id,observation_id,action,reviewer,note,created_at
                ) VALUES(?,?,?,?,?,?)
                """,
                (
                    f"train-review-{uuid.uuid4().hex}",
                    observation_id,
                    action,
                    reviewer[:200],
                    str(note or "")[:4000],
                    ts,
                ),
            )
            row = c.execute(
                "SELECT * FROM training_candidates WHERE observation_id=?",
                (observation_id,),
            ).fetchone()
        return self._training_row(row)

    def _training_row(self, row: sqlite3.Row | None) -> dict[str, Any] | None:
        if row is None:
            return None
        item = dict(row)
        item["metadata"] = self._decode_json(item.pop("metadata_json"))
        return item

    def review_observation(self, observation_id: str, action: str, reviewer: str, note: str = "") -> dict[str, Any]:
        action = str(action or "").strip().lower()
        reviewer = str(reviewer or "").strip()
        if action not in {"approved", "rejected", "outdated"}:
            raise ValueError("unsupported review action")
        if not reviewer:
            raise ValueError("reviewer is required")
        with self.connect() as c:
            row = c.execute("SELECT * FROM observations WHERE observation_id=?", (observation_id,)).fetchone()
            if row is None:
                raise KeyError(observation_id)
            ts = now()
            c.execute(
                "UPDATE observations SET review_state=?,updated_at=? WHERE observation_id=?",
                (action, ts, observation_id),
            )
            c.execute(
                """
                INSERT INTO observation_reviews(review_id,observation_id,action,reviewer,note,created_at)
                VALUES(?,?,?,?,?,?)
                """,
                (f"learn-review-{uuid.uuid4().hex}", observation_id, action, reviewer[:200], str(note or "")[:4000], ts),
            )
            training = c.execute(
                "SELECT status FROM training_candidates WHERE observation_id=?",
                (observation_id,),
            ).fetchone()
            if training is not None:
                next_training = "pending" if action == "approved" else "blocked"
                c.execute(
                    """
                    UPDATE training_candidates
                    SET status=?,updated_at=?
                    WHERE observation_id=?
                    """,
                    (next_training, ts, observation_id),
                )
        return self.get_observation(observation_id)

    def get_source(self, source_id: str) -> dict[str, Any]:
        with self.connect() as c:
            row = c.execute(
                "SELECT * FROM sources WHERE source_id=?",
                (str(source_id or "").strip(),),
            ).fetchone()
            if row is None:
                raise KeyError(source_id)
            item = self._source_row(row) or {}
            people = c.execute(
                "SELECT person_id FROM source_people WHERE source_id=? ORDER BY person_id",
                (item["source_id"],),
            ).fetchall()
        item["related_person_ids"] = [
            str(person["person_id"]) for person in people
        ]
        return item

    def list_observations(
        self,
        *,
        review_state: str | None = None,
        training_status: str | None = None,
        source_kind: str | None = None,
        source_id: str | None = None,
        limit: int = 1000,
        offset: int = 0,
    ) -> list[dict[str, Any]]:
        limit = max(1, min(int(limit), 10000))
        offset = max(0, int(offset))
        clauses = []
        args: list[Any] = []
        if review_state:
            clauses.append("o.review_state=?")
            args.append(str(review_state).strip().lower())
        if training_status:
            value = str(training_status).strip().lower()
            if value not in TRAINING_STATES:
                raise ValueError("unsupported training status")
            clauses.append("t.status=?")
            args.append(value)
        if source_kind:
            clauses.append("s.source_kind=?")
            args.append(str(source_kind).strip().lower())
        if source_id:
            clauses.append("o.source_id=?")
            args.append(str(source_id).strip())
        where = (" WHERE " + " AND ".join(clauses)) if clauses else ""
        with self.connect() as c:
            rows = c.execute(
                """
                SELECT o.*, t.status AS training_status
                FROM observations o
                JOIN sources s ON s.source_id=o.source_id
                LEFT JOIN training_candidates t
                  ON t.observation_id=o.observation_id
                """
                + where
                + " ORDER BY o.updated_at DESC,o.observation_id DESC LIMIT ? OFFSET ?",
                (*args, limit, offset),
            ).fetchall()
        return [self._observation_row(row) or {} for row in rows]

    def observation_inventory(
        self,
        *,
        review_state: str | None = None,
        training_status: str | None = None,
        source_kind: str | None = None,
        source_id: str | None = None,
        limit: int = 100,
        offset: int = 0,
    ) -> dict[str, Any]:
        limit = max(1, min(int(limit), 500))
        offset = max(0, int(offset))
        clauses = []
        args: list[Any] = []
        if review_state:
            value = str(review_state).strip().lower()
            if value not in REVIEW_STATES:
                raise ValueError("unsupported learning review state")
            clauses.append("o.review_state=?")
            args.append(value)
        if training_status:
            value = str(training_status).strip().lower()
            if value not in TRAINING_STATES:
                raise ValueError("unsupported training status")
            clauses.append("t.status=?")
            args.append(value)
        if source_kind:
            clauses.append("s.source_kind=?")
            args.append(str(source_kind).strip().lower())
        if source_id:
            clauses.append("o.source_id=?")
            args.append(str(source_id).strip())
        where = (" WHERE " + " AND ".join(clauses)) if clauses else ""
        with self.connect() as c:
            total = int(
                c.execute(
                    """
                    SELECT COUNT(*) FROM observations o
                    JOIN sources s ON s.source_id=o.source_id
                    LEFT JOIN training_candidates t
                      ON t.observation_id=o.observation_id
                    """
                    + where,
                    tuple(args),
                ).fetchone()[0]
            )
        items = self.list_observations(
            review_state=review_state,
            training_status=training_status,
            source_kind=source_kind,
            source_id=source_id,
            limit=limit,
            offset=offset,
        )
        next_offset = offset + len(items)
        return {
            "ok": True,
            "schema": "MSC-LEARNING-OBSERVATION-INVENTORY-1.0",
            "total": total,
            "offset": offset,
            "limit": limit,
            "observations": items,
            "next_offset": next_offset if next_offset < total else None,
            "complete": next_offset >= total,
        }

    def get_observation(self, observation_id: str) -> dict[str, Any]:
        with self.connect() as c:
            row = c.execute("SELECT * FROM observations WHERE observation_id=?", (observation_id,)).fetchone()
            if row is None:
                raise KeyError(observation_id)
            item = self._observation_row(row) or {}
            reviews = [dict(r) for r in c.execute(
                "SELECT * FROM observation_reviews WHERE observation_id=? ORDER BY created_at DESC, review_id DESC",
                (observation_id,),
            ).fetchall()]
        item["reviews"] = reviews
        with self.connect() as c:
            training = c.execute(
                "SELECT * FROM training_candidates WHERE observation_id=?",
                (observation_id,),
            ).fetchone()
            training_reviews = []
            if training is not None:
                training_reviews = [
                    dict(r)
                    for r in c.execute(
                        """
                        SELECT * FROM training_candidate_reviews
                        WHERE observation_id=?
                        ORDER BY created_at DESC, review_id DESC
                        """,
                        (observation_id,),
                    ).fetchall()
                ]
        item["training_candidate"] = self._training_row(training)
        item["training_reviews"] = training_reviews
        return item

    def context(self, *, person_id: str | None = None, limit: int = 100) -> dict[str, Any]:
        limit = max(1, min(int(limit), 5000))
        sql = """
            SELECT o.*, s.source_kind, s.source_ref, s.person_id, s.modality,
                   s.content_sha256, s.authorization_scope
            FROM observations o
            JOIN sources s ON s.source_id=o.source_id
            WHERE o.review_state='approved' AND s.status='registered'
        """
        args: list[Any] = []
        if person_id:
            sql += """
                AND (
                    s.person_id=?
                    OR EXISTS (
                        SELECT 1 FROM source_people sp
                        WHERE sp.source_id=s.source_id AND sp.person_id=?
                    )
                )
            """
            args.extend([person_id, person_id])
        sql += " ORDER BY o.updated_at DESC, o.observation_id DESC LIMIT ?"
        args.append(limit)
        with self.connect() as c:
            rows = c.execute(sql, tuple(args)).fetchall()
            items = []
            for row in rows:
                item = dict(row)
                item["value"] = self._decode_json(item.pop("value_json"))
                people = c.execute(
                    "SELECT person_id FROM source_people WHERE source_id=? ORDER BY person_id",
                    (item["source_id"],),
                ).fetchall()
                item["related_person_ids"] = [str(person["person_id"]) for person in people]
                items.append(item)
        return {
            "ok": True,
            "schema": "MSC-LEARNING-CONTEXT-1.0",
            "person_id": person_id,
            "items": items,
            "count": len(items),
            "policy": {
                "approved_only": True,
                "source_provenance_included": True,
                "raw_source_bytes_included": False,
            },
        }

    def state(self, limit: int = 100) -> dict[str, Any]:
        limit = max(1, min(int(limit), 500))
        with self.connect() as c:
            sources = []
            for row in c.execute(
                "SELECT * FROM sources ORDER BY updated_at DESC, source_id DESC LIMIT ?", (limit,)
            ).fetchall():
                item = self._source_row(row) or {}
                people = c.execute(
                    "SELECT person_id FROM source_people WHERE source_id=? ORDER BY person_id",
                    (item["source_id"],),
                ).fetchall()
                item["related_person_ids"] = [str(person["person_id"]) for person in people]
                sources.append(item)
            observations = []
            for row in c.execute(
                "SELECT * FROM observations ORDER BY updated_at DESC, observation_id DESC LIMIT ?", (limit,)
            ).fetchall():
                item = self._observation_row(row) or {}
                training = c.execute(
                    "SELECT status FROM training_candidates WHERE observation_id=?",
                    (item["observation_id"],),
                ).fetchone()
                item["training_status"] = (
                    str(training["status"]) if training is not None else None
                )
                observations.append(item)
            summary = {
                "sources": int(c.execute("SELECT COUNT(*) FROM sources").fetchone()[0]),
                "active_sources": int(c.execute("SELECT COUNT(*) FROM sources WHERE status='registered'").fetchone()[0]),
                "superseded_sources": int(c.execute("SELECT COUNT(*) FROM sources WHERE status='superseded'").fetchone()[0]),
                "rejected_sources": int(c.execute("SELECT COUNT(*) FROM sources WHERE status='rejected'").fetchone()[0]),
                "observations": int(c.execute("SELECT COUNT(*) FROM observations").fetchone()[0]),
                "pending": int(c.execute("SELECT COUNT(*) FROM observations WHERE review_state='pending'").fetchone()[0]),
                "approved": int(c.execute("SELECT COUNT(*) FROM observations WHERE review_state='approved'").fetchone()[0]),
                "rejected": int(c.execute("SELECT COUNT(*) FROM observations WHERE review_state='rejected'").fetchone()[0]),
                "reviews": int(c.execute("SELECT COUNT(*) FROM observation_reviews").fetchone()[0]),
                "training_candidates": int(c.execute("SELECT COUNT(*) FROM training_candidates").fetchone()[0]),
                "training_waiting": int(c.execute("SELECT COUNT(*) FROM training_candidates WHERE status='waiting_learning_review'").fetchone()[0]),
                "training_pending": int(c.execute("SELECT COUNT(*) FROM training_candidates WHERE status='pending'").fetchone()[0]),
                "training_approved": int(c.execute("SELECT COUNT(*) FROM training_candidates WHERE status='approved'").fetchone()[0]),
                "training_rejected": int(c.execute("SELECT COUNT(*) FROM training_candidates WHERE status='rejected'").fetchone()[0]),
                "training_blocked": int(c.execute("SELECT COUNT(*) FROM training_candidates WHERE status='blocked'").fetchone()[0]),
                "ingest_sources": int(c.execute(
                    "SELECT COUNT(*) FROM sources WHERE source_kind='ingest_artifact'"
                ).fetchone()[0]),
                "ingest_pending": int(c.execute(
                    """
                    SELECT COUNT(*) FROM observations o
                    JOIN sources s ON s.source_id=o.source_id
                    WHERE s.source_kind='ingest_artifact'
                      AND o.review_state='pending'
                    """
                ).fetchone()[0]),
                "ingest_approved": int(c.execute(
                    """
                    SELECT COUNT(*) FROM observations o
                    JOIN sources s ON s.source_id=o.source_id
                    WHERE s.source_kind='ingest_artifact'
                      AND o.review_state='approved'
                    """
                ).fetchone()[0]),
                "ingest_training_waiting": int(c.execute(
                    """
                    SELECT COUNT(*) FROM training_candidates t
                    JOIN observations o ON o.observation_id=t.observation_id
                    JOIN sources s ON s.source_id=o.source_id
                    WHERE s.source_kind='ingest_artifact'
                      AND t.status='waiting_learning_review'
                    """
                ).fetchone()[0]),
                "ingest_training_pending": int(c.execute(
                    """
                    SELECT COUNT(*) FROM training_candidates t
                    JOIN observations o ON o.observation_id=t.observation_id
                    JOIN sources s ON s.source_id=o.source_id
                    WHERE s.source_kind='ingest_artifact'
                      AND t.status='pending'
                    """
                ).fetchone()[0]),
            }
        return {
            "ok": True,
            "schema": "MSC-LEARNING-FABRIC-1.0",
            "summary": summary,
            "sources": sources,
            "observations": observations,
            "derivation_types": sorted(DERIVATION_TYPES),
            "review_states": sorted(REVIEW_STATES),
            "policy": {
                "candidate_before_authority": True,
                "review_required_for_context": True,
                "raw_source_bytes_copied": False,
                "automatic_authoritative_promotion": False,
                "provenance_required": True,
                "multi_person_sources": True,
            },
        }
