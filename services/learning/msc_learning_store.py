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


DERIVATION_TYPES = {"observed", "extracted", "inferred", "self_supplied", "documented"}
REVIEW_STATES = {"pending", "approved", "rejected", "outdated"}


def now() -> str:
    return datetime.datetime.now(datetime.timezone.utc).isoformat()


class LearningFabricStore:
    def __init__(self, db_path: Path | str):
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init()

    def connect(self) -> sqlite3.Connection:
        c = sqlite3.connect(self.db_path)
        c.row_factory = sqlite3.Row
        c.execute("PRAGMA journal_mode=WAL")
        c.execute("PRAGMA foreign_keys=ON")
        return c

    def _init(self) -> None:
        with self.connect() as c:
            c.executescript(
                """
                CREATE TABLE IF NOT EXISTS sources (
                    source_id TEXT PRIMARY KEY,
                    source_kind TEXT NOT NULL,
                    source_ref TEXT NOT NULL,
                    person_id TEXT,
                    project_ref TEXT,
                    evidence_tier TEXT,
                    source_role TEXT,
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
                    relationship TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    PRIMARY KEY(source_id, person_id, relationship),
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
                """
            )
            columns = {row["name"] for row in c.execute("PRAGMA table_info(sources)").fetchall()}
            for name in ("project_ref", "evidence_tier", "source_role"):
                if name not in columns:
                    c.execute(f"ALTER TABLE sources ADD COLUMN {name} TEXT")

    @staticmethod
    def _decode_json(raw: str) -> Any:
        try:
            return json.loads(raw)
        except Exception:
            return raw

    def _source_row(self, row: sqlite3.Row | None, c: sqlite3.Connection | None = None) -> dict[str, Any] | None:
        if row is None:
            return None
        item = dict(row)
        item["metadata"] = self._decode_json(item.pop("metadata_json"))
        if c is not None:
            item["related_people"] = [
                {"person_id": str(x["person_id"]), "relationship": str(x["relationship"])}
                for x in c.execute(
                    "SELECT person_id,relationship FROM source_people WHERE source_id=? ORDER BY relationship,person_id",
                    (item["source_id"],),
                ).fetchall()
            ]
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
        project_ref: str | None = None,
        evidence_tier: str | None = None,
        source_role: str | None = None,
        related_person_ids: list[str] | None = None,
        content_sha256: str | None = None,
        authorization_scope: str = "owner",
        metadata: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        source_kind = str(source_kind or "").strip().lower()
        source_ref = str(source_ref or "").strip()
        modality = str(modality or "").strip().lower()
        authorization_scope = str(authorization_scope or "").strip().lower()
        person_id = str(person_id or "").strip() or None
        project_ref = str(project_ref or "").strip() or None
        evidence_tier = str(evidence_tier or "").strip() or None
        source_role = str(source_role or "").strip() or None
        related_people = sorted(set(
            str(x).strip() for x in (related_person_ids or []) if str(x).strip()
        ))
        if person_id and person_id not in related_people:
            related_people.insert(0, person_id)
        if not source_kind or not source_ref or not modality:
            raise ValueError("source_kind, source_ref, and modality are required")
        if not authorization_scope:
            raise ValueError("authorization_scope is required")
        ts = now()
        with self.connect() as c:
            existing = c.execute(
                "SELECT * FROM sources WHERE source_kind=? AND source_ref=?",
                (source_kind, source_ref),
            ).fetchone()
            if existing is not None:
                c.execute(
                    """
                    UPDATE sources SET person_id=?,project_ref=?,evidence_tier=?,source_role=?,
                        modality=?, content_sha256=?, authorization_scope=?, metadata_json=?, updated_at=?
                    WHERE source_id=?
                    """,
                    (
                        person_id, project_ref, evidence_tier, source_role, modality,
                        content_sha256, authorization_scope,
                        json.dumps(metadata or {}, ensure_ascii=False, sort_keys=True),
                        ts, existing["source_id"],
                    ),
                )
                c.execute("DELETE FROM source_people WHERE source_id=?", (existing["source_id"],))
                for related in related_people:
                    c.execute(
                        "INSERT OR IGNORE INTO source_people(source_id,person_id,relationship,created_at) VALUES(?,?,?,?)",
                        (existing["source_id"], related, "primary" if related == person_id else "related", ts),
                    )
                row = c.execute("SELECT * FROM sources WHERE source_id=?", (existing["source_id"],)).fetchone()
                return self._source_row(row, c) or {}
            source_id = f"learn-src-{uuid.uuid4().hex}"
            c.execute(
                """
                INSERT INTO sources(
                    source_id,source_kind,source_ref,person_id,project_ref,evidence_tier,source_role,modality,
                    content_sha256,authorization_scope,status,metadata_json,
                    created_at,updated_at
                ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                """,
                (
                    source_id, source_kind, source_ref, person_id, project_ref, evidence_tier, source_role, modality,
                    content_sha256, authorization_scope, "registered",
                    json.dumps(metadata or {}, ensure_ascii=False, sort_keys=True),
                    ts, ts,
                ),
            )
            for related in related_people:
                c.execute(
                    "INSERT OR IGNORE INTO source_people(source_id,person_id,relationship,created_at) VALUES(?,?,?,?)",
                    (source_id, related, "primary" if related == person_id else "related", ts),
                )
            row = c.execute("SELECT * FROM sources WHERE source_id=?", (source_id,)).fetchone()
            result = self._source_row(row, c)
        return result or {}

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
            if c.execute("SELECT 1 FROM sources WHERE source_id=?", (source_id,)).fetchone() is None:
                raise KeyError(source_id)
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

    def ensure_observation(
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
        """Idempotently register an observation produced from one source."""
        value_json = json.dumps(value, ensure_ascii=False, sort_keys=True)
        with self.connect() as c:
            row = c.execute(
                """
                SELECT * FROM observations
                WHERE source_id=? AND feature_type=? AND value_json=? AND extractor=?
                ORDER BY created_at,observation_id
                LIMIT 1
                """,
                (source_id, str(feature_type or "").strip(), value_json, str(extractor or "").strip()),
            ).fetchone()
        if row is not None:
            return self._observation_row(row) or {}
        return self.add_observation(
            source_id=source_id,
            feature_type=feature_type,
            value=value,
            confidence=confidence,
            derivation_type=derivation_type,
            extractor=extractor,
            review_state=review_state,
        )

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
        return self.get_observation(observation_id)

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
        return item

    def context(self, *, person_id: str | None = None, limit: int = 100) -> dict[str, Any]:
        limit = max(1, min(int(limit), 500))
        sql = """
            SELECT o.*, s.source_kind, s.source_ref, s.person_id, s.project_ref,
                   s.evidence_tier, s.source_role, s.modality,
                   s.content_sha256, s.authorization_scope
            FROM observations o
            JOIN sources s ON s.source_id=o.source_id
            WHERE o.review_state='approved'
        """
        args: list[Any] = []
        if person_id:
            sql += """ AND (
                s.person_id=?
                OR EXISTS (
                    SELECT 1 FROM source_people sp
                    WHERE sp.source_id=s.source_id AND sp.person_id=?
                )
            )"""
            args.extend([person_id, person_id])
        sql += " ORDER BY o.updated_at DESC, o.observation_id DESC LIMIT ?"
        args.append(limit)
        with self.connect() as c:
            rows = c.execute(sql, tuple(args)).fetchall()
            items = []
            for row in rows:
                item = dict(row)
                item["value"] = self._decode_json(item.pop("value_json"))
                item["related_people"] = [
                    {"person_id": str(x["person_id"]), "relationship": str(x["relationship"])}
                    for x in c.execute(
                        "SELECT person_id,relationship FROM source_people WHERE source_id=? ORDER BY relationship,person_id",
                        (item["source_id"],),
                    ).fetchall()
                ]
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
            sources = [self._source_row(r, c) for r in c.execute(
                "SELECT * FROM sources ORDER BY updated_at DESC, source_id DESC LIMIT ?", (limit,)
            ).fetchall()]
            observations = [self._observation_row(r) for r in c.execute(
                "SELECT * FROM observations ORDER BY updated_at DESC, observation_id DESC LIMIT ?", (limit,)
            ).fetchall()]
            summary = {
                "sources": int(c.execute("SELECT COUNT(*) FROM sources").fetchone()[0]),
                "observations": int(c.execute("SELECT COUNT(*) FROM observations").fetchone()[0]),
                "pending": int(c.execute("SELECT COUNT(*) FROM observations WHERE review_state='pending'").fetchone()[0]),
                "approved": int(c.execute("SELECT COUNT(*) FROM observations WHERE review_state='approved'").fetchone()[0]),
                "rejected": int(c.execute("SELECT COUNT(*) FROM observations WHERE review_state='rejected'").fetchone()[0]),
                "reviews": int(c.execute("SELECT COUNT(*) FROM observation_reviews").fetchone()[0]),
                "source_people_links": int(c.execute("SELECT COUNT(*) FROM source_people").fetchone()[0]),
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
                "multi_person_sources_supported": True,
                "project_and_evidence_tier_preserved": True,
            },
        }
