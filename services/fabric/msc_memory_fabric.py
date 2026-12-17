#!/usr/bin/env python3
"""Memory Fabric v2 for MSC.

A differentiated, inspectable memory substrate layered beside the cognitive
fabric graph.  It keeps semantic, episodic, procedural, working, relational,
temporal and provenance memories distinct while allowing explicit links,
retrieval, consolidation and bounded salience decay.

This module does not execute external actions and never opens downstream
service databases.  It owns only its Master-local SQLite state and emits graph
signals through the supplied cognitive fabric store.
"""
from __future__ import annotations

import hashlib
import json
import math
import re
import sqlite3
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path

from services.storage.msc_sqlite import durable_connect
from services.fabric.msc_evidence_lineage import native_lineage
from services.fabric.msc_context_relevance import scope_allowed, overlap as objective_overlap, receipt as relevance_receipt
from services.fabric.msc_semantic_selection import Selector, SCAN_LIMIT, ROW_BYTES
from typing import Any, Iterable


SCHEMA = "MSC-MEMORY-FABRIC-2.1"
MEMORY_KINDS = {
    "semantic",
    "episodic",
    "procedural",
    "working",
    "relational",
    "temporal",
    "provenance",
}
_KIND_FABRIC = {
    "semantic": "semantic_memory",
    "episodic": "episodic_memory",
    "procedural": "procedural_memory",
    "working": "working_memory",
    "relational": "relational_memory",
    "temporal": "timeline",
    "provenance": "provenance",
}
_TOKEN_RE = re.compile(r"[a-z0-9][a-z0-9_-]{1,63}", re.I)
_BACKUP_LABEL_RE = re.compile(r"[^a-z0-9._-]+", re.I)


def _content_sha256(content: str) -> str:
    return hashlib.sha256(str(content).encode("utf-8")).hexdigest()


def _file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        while True:
            chunk = stream.read(1024 * 1024)
            if not chunk:
                break
            digest.update(chunk)
    return digest.hexdigest()


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _clamp(value: float, low: float = 0.0, high: float = 1.0) -> float:
    return max(low, min(high, float(value)))


def _tokens(value: str) -> set[str]:
    return {m.group(0).lower() for m in _TOKEN_RE.finditer(value or "")}


def _clean_tags(tags: Iterable[str]) -> list[str]:
    return sorted({str(x).strip().lower()[:80] for x in tags if str(x).strip()})[:48]


class MemoryFabricStore:
    """Master-owned differentiated memory store with deterministic retrieval."""

    def __init__(self, db_path: str | Path, fabric: Any | None = None):
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.fabric = fabric
        self._lock = threading.RLock()
        self._init_db()

    def _connect(self) -> sqlite3.Connection:
        return durable_connect(self.db_path, timeout=10.0)

    def _init_db(self) -> None:
        with self._lock, self._connect() as con:
            con.executescript(
                """
                CREATE TABLE IF NOT EXISTS memories (
                    memory_id TEXT PRIMARY KEY,
                    kind TEXT NOT NULL,
                    subject TEXT NOT NULL,
                    content TEXT NOT NULL,
                    content_sha256 TEXT,
                    tags_json TEXT NOT NULL,
                    importance REAL NOT NULL,
                    confidence REAL NOT NULL,
                    salience REAL NOT NULL,
                    status TEXT NOT NULL,
                    source_kind TEXT,
                    source_ref TEXT,
                    person_ref TEXT,
                    session_ref TEXT,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    last_accessed_at TEXT,
                    access_count INTEGER NOT NULL DEFAULT 0
                );
                CREATE INDEX IF NOT EXISTS idx_memories_kind_status ON memories(kind,status,updated_at DESC);
                CREATE INDEX IF NOT EXISTS idx_memories_person ON memories(person_ref,updated_at DESC);
                CREATE INDEX IF NOT EXISTS idx_memories_session ON memories(session_ref,updated_at DESC);

                CREATE TABLE IF NOT EXISTS memory_links (
                    source_id TEXT NOT NULL,
                    target_id TEXT NOT NULL,
                    relation TEXT NOT NULL,
                    weight REAL NOT NULL,
                    evidence TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    PRIMARY KEY(source_id,target_id,relation),
                    FOREIGN KEY(source_id) REFERENCES memories(memory_id),
                    FOREIGN KEY(target_id) REFERENCES memories(memory_id)
                );
                CREATE INDEX IF NOT EXISTS idx_memory_links_target ON memory_links(target_id,relation);

                CREATE TABLE IF NOT EXISTS memory_events (
                    event_id TEXT PRIMARY KEY,
                    event_type TEXT NOT NULL,
                    memory_id TEXT,
                    payload_json TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_memory_events_created ON memory_events(created_at DESC);

                CREATE TABLE IF NOT EXISTS consolidation_runs (
                    run_id TEXT PRIMARY KEY,
                    source_ids_json TEXT NOT NULL,
                    result_memory_id TEXT,
                    mode TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
                """
            )
            columns = {
                str(row["name"])
                for row in con.execute("PRAGMA table_info(memories)").fetchall()
            }
            if "content_sha256" not in columns:
                con.execute("ALTER TABLE memories ADD COLUMN content_sha256 TEXT")
            rows = con.execute(
                """
                SELECT memory_id,content
                FROM memories
                WHERE content_sha256 IS NULL OR length(content_sha256)<>64
                """
            ).fetchall()
            for row in rows:
                con.execute(
                    "UPDATE memories SET content_sha256=? WHERE memory_id=?",
                    (_content_sha256(row["content"]), row["memory_id"]),
                )

    def _emit(self, event_type: str, memory_id: str | None, payload: dict[str, Any] | None = None) -> str:
        event_id = str(uuid.uuid4())
        with self._lock, self._connect() as con:
            con.execute(
                "INSERT INTO memory_events VALUES(?,?,?,?,?)",
                (event_id, event_type, memory_id, json.dumps(payload or {}, sort_keys=True), _now()),
            )
        return event_id

    def _pulse(self, source: str, target: str, strength: float, kind: str, payload: dict[str, Any]) -> None:
        if self.fabric is None:
            return
        try:
            self.fabric.pulse(source, target, strength=_clamp(strength), kind=kind, payload=payload)
        except (TypeError, ValueError):
            # Memory persistence remains authoritative even if a graph extension
            # is temporarily unavailable during a rolling upgrade.
            return

    @staticmethod
    def _record(row: sqlite3.Row) -> dict[str, Any]:
        return {
            "memory_id": row["memory_id"],
            "kind": row["kind"],
            "subject": row["subject"],
            "content": row["content"],
            "content_sha256": row["content_sha256"],
            "tags": json.loads(row["tags_json"] or "[]"),
            "importance": float(row["importance"]),
            "confidence": float(row["confidence"]),
            "salience": float(row["salience"]),
            "status": row["status"],
            "source_kind": row["source_kind"],
            "source_ref": row["source_ref"],
            "person_ref": row["person_ref"],
            "session_ref": row["session_ref"],
            "created_at": row["created_at"],
            "updated_at": row["updated_at"],
            "last_accessed_at": row["last_accessed_at"],
            "access_count": int(row["access_count"]),
        }

    def encode(
        self,
        *,
        kind: str,
        subject: str,
        content: str,
        tags: Iterable[str] = (),
        importance: float = 0.5,
        confidence: float = 0.7,
        salience: float | None = None,
        source_kind: str | None = None,
        source_ref: str | None = None,
        person_ref: str | None = None,
        session_ref: str | None = None,
    ) -> dict[str, Any]:
        kind = str(kind or "").strip().lower()
        if kind not in MEMORY_KINDS:
            raise ValueError(f"kind must be one of: {', '.join(sorted(MEMORY_KINDS))}")
        subject = str(subject or "").strip()[:280]
        content = str(content or "").strip()
        if not subject:
            raise ValueError("subject is required")
        if not content:
            raise ValueError("content is required")
        if len(content) > 30000:
            raise ValueError("content exceeds 30000 characters")
        tags = _clean_tags(tags)
        importance = _clamp(importance)
        confidence = _clamp(confidence)
        salience = _clamp(salience if salience is not None else max(0.25, (importance + confidence) / 2.0))
        memory_id = str(uuid.uuid4())
        content_sha256 = _content_sha256(content)
        now = _now()
        with self._lock, self._connect() as con:
            con.execute(
                """INSERT INTO memories(
                       memory_id,kind,subject,content,content_sha256,tags_json,importance,confidence,salience,status,
                       source_kind,source_ref,person_ref,session_ref,created_at,updated_at,last_accessed_at,access_count
                   ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,0)""",
                (
                    memory_id, kind, subject, content, content_sha256, json.dumps(tags), importance, confidence, salience, "active",
                    str(source_kind)[:80] if source_kind else None,
                    str(source_ref)[:300] if source_ref else None,
                    str(person_ref)[:200] if person_ref else None,
                    str(session_ref)[:200] if session_ref else None,
                    now, now, None,
                ),
            )
            con.execute(
                "INSERT INTO memory_events VALUES(?,?,?,?,?)",
                (str(uuid.uuid4()), "ENCODE", memory_id, json.dumps({"kind": kind, "subject": subject, "tags": tags}, sort_keys=True), now),
            )
        target = _KIND_FABRIC[kind]
        self._pulse("learning", target, max(0.35, importance), "memory-encode", {"memory_id": memory_id, "kind": kind})
        if kind != "working":
            self._pulse(target, "retrieval", max(0.25, confidence * 0.65), "memory-index", {"memory_id": memory_id})
        return {"ok": True, "memory": self.get(memory_id)}

    def get(self, memory_id: str) -> dict[str, Any] | None:
        with self._lock, self._connect() as con:
            row = con.execute("SELECT * FROM memories WHERE memory_id=?", (str(memory_id),)).fetchone()
        return self._record(row) if row else None

    def recheck_context_records(self, goal, records):
        """Read exact retained records and native ancestor lineage in one read transaction."""
        if type(records) is not list or len(records)>10:
            return False
        with self._lock, self._connect() as con:
            con.execute("BEGIN")
            for old in records:
                row=con.execute("SELECT * FROM memories WHERE memory_id=? AND status='active' AND person_ref IS NULL AND session_ref IS NULL",
                    (old["memory_id"],)).fetchone()
                if row is None:
                    return False
                current=self._record(row)
                if (not scope_allowed(current) or not objective_overlap(goal,current)
                        or any(current[k]!=old.get(k) for k in current)
                        or native_lineage(con,current)!=old.get("native_lineage")):
                    return False
        return True

    def by_source_refs(
        self,
        source_kind: str,
        source_refs: Iterable[str],
        *,
        kind: str | None = None,
        include_archived: bool = False,
        limit: int = 500,
    ) -> list[dict[str, Any]]:
        """Return bounded Memory records materialized from exact source references."""
        source_kind = str(source_kind or "").strip()
        refs = sorted({
            str(value or "").strip()
            for value in source_refs
            if str(value or "").strip()
        })[:800]
        if not source_kind or not refs:
            return []
        if kind is not None:
            kind = str(kind or "").strip().lower()
            if kind not in MEMORY_KINDS:
                raise ValueError(f"kind must be one of: {', '.join(sorted(MEMORY_KINDS))}")
        limit = max(1, min(int(limit), 800))
        placeholders = ",".join("?" for _ in refs)
        sql = (
            "SELECT * FROM memories "
            f"WHERE source_kind=? AND source_ref IN ({placeholders})"
        )
        params: list[Any] = [source_kind, *refs]
        if kind is not None:
            sql += " AND kind=?"
            params.append(kind)
        if not include_archived:
            sql += " AND status='active'"
        sql += " ORDER BY updated_at DESC,memory_id DESC LIMIT ?"
        params.append(limit)
        with self._lock, self._connect() as con:
            rows = con.execute(sql, params).fetchall()
        return [self._record(row) for row in rows]

    def upsert_provenance(
        self,
        *,
        source_ref: str,
        subject: str,
        content: str,
        tags: Iterable[str] = (),
        person_ref: str | None = None,
        importance: float = 0.72,
        confidence: float = 1.0,
    ) -> dict[str, Any]:
        """Persist factual ingest provenance without promoting semantic claims."""
        source_ref = str(source_ref or "").strip()[:300]
        if not source_ref:
            raise ValueError("source_ref is required")
        subject = str(subject or "").strip()[:280]
        content = str(content or "").strip()
        if not subject or not content:
            raise ValueError("subject and content are required")
        if len(content) > 30000:
            raise ValueError("content exceeds 30000 characters")
        content_sha256 = _content_sha256(content)
        clean_tags = _clean_tags(tags)
        importance = _clamp(importance)
        confidence = _clamp(confidence)
        now = _now()

        with self._lock, self._connect() as con:
            row = con.execute(
                """
                SELECT * FROM memories
                WHERE kind='provenance'
                  AND source_kind='ingest_artifact'
                  AND source_ref=?
                  AND status='active'
                ORDER BY created_at ASC
                LIMIT 1
                """,
                (source_ref,),
            ).fetchone()
            if row is not None:
                memory_id = str(row["memory_id"])
                salience = max(
                    float(row["salience"]),
                    _clamp(max(0.25, (importance + confidence) / 2.0)),
                )
                con.execute(
                    """
                    UPDATE memories SET
                        subject=?,content=?,content_sha256=?,tags_json=?,importance=?,confidence=?,
                        salience=?,person_ref=?,updated_at=?
                    WHERE memory_id=?
                    """,
                    (
                        subject,
                        content,
                        content_sha256,
                        json.dumps(clean_tags),
                        importance,
                        confidence,
                        salience,
                        str(person_ref)[:200] if person_ref else None,
                        now,
                        memory_id,
                    ),
                )
                con.execute(
                    "INSERT INTO memory_events VALUES(?,?,?,?,?)",
                    (
                        str(uuid.uuid4()),
                        "PROVENANCE_UPDATE",
                        memory_id,
                        json.dumps(
                            {
                                "source_kind": "ingest_artifact",
                                "source_ref": source_ref,
                            },
                            sort_keys=True,
                        ),
                        now,
                    ),
                )
                current = con.execute(
                    "SELECT * FROM memories WHERE memory_id=?",
                    (memory_id,),
                ).fetchone()
                result = self._record(current)
                deduplicated = True
            else:
                memory_id = str(uuid.uuid4())
                salience = _clamp(max(0.25, (importance + confidence) / 2.0))
                con.execute(
                    """INSERT INTO memories(
                           memory_id,kind,subject,content,content_sha256,tags_json,importance,confidence,salience,status,
                           source_kind,source_ref,person_ref,session_ref,created_at,updated_at,last_accessed_at,access_count
                       ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,0)""",
                    (
                        memory_id,
                        "provenance",
                        subject,
                        content,
                        content_sha256,
                        json.dumps(clean_tags),
                        importance,
                        confidence,
                        salience,
                        "active",
                        "ingest_artifact",
                        source_ref,
                        str(person_ref)[:200] if person_ref else None,
                        None,
                        now,
                        now,
                        None,
                    ),
                )
                con.execute(
                    "INSERT INTO memory_events VALUES(?,?,?,?,?)",
                    (
                        str(uuid.uuid4()),
                        "PROVENANCE_ENCODE",
                        memory_id,
                        json.dumps(
                            {
                                "source_kind": "ingest_artifact",
                                "source_ref": source_ref,
                            },
                            sort_keys=True,
                        ),
                        now,
                    ),
                )
                current = con.execute(
                    "SELECT * FROM memories WHERE memory_id=?",
                    (memory_id,),
                ).fetchone()
                result = self._record(current)
                deduplicated = False

        self._pulse(
            "provenance",
            "retrieval",
            max(0.35, confidence * 0.7),
            "ingest-evidence",
            {"memory_id": memory_id, "artifact_id": source_ref},
        )
        return {"ok": True, "deduplicated": deduplicated, "memory": result}

    def recall(
        self,
        *,
        query: str,
        kinds: Iterable[str] | None = None,
        limit: int = 12,
        person_ref: str | None = None,
        session_ref: str | None = None,
        min_confidence: float = 0.0,
        touch: bool = True,
        context_goal: str | None = None,
    ) -> dict[str, Any]:
        query = str(query or "").strip()[:8000]
        wanted = {str(x).strip().lower() for x in (kinds or MEMORY_KINDS)}
        invalid = wanted - MEMORY_KINDS
        if invalid:
            raise ValueError(f"unknown memory kinds: {', '.join(sorted(invalid))}")
        limit = max(1, min(100, int(limit)))
        min_confidence = _clamp(min_confidence)
        q_tokens = _tokens(query)

        sql = "SELECT * FROM memories WHERE status='active' AND confidence>=?"
        params: list[Any] = [min_confidence]
        if context_goal is not None:
            # A legacy cycle has no authorized person/session scope.
            sql += " AND person_ref IS NULL AND session_ref IS NULL"
        if person_ref:
            sql += " AND (person_ref=? OR person_ref IS NULL)"
            params.append(str(person_ref))
        if session_ref:
            sql += " AND (session_ref=? OR session_ref IS NULL)"
            params.append(str(session_ref))
        if context_goal is not None:
            sql += " AND kind IN ("+",".join("?" for _ in sorted(wanted))+")"
            params.extend(sorted(wanted))
            sql += " AND length(CAST(content AS BLOB))+length(CAST(subject AS BLOB))+length(CAST(tags_json AS BLOB))<=?"
            params.append(ROW_BYTES)
            sql += " ORDER BY updated_at DESC,memory_id LIMIT "+str(SCAN_LIMIT+1)
        else:
            sql += " ORDER BY updated_at DESC LIMIT 2000"
        with self._lock, self._connect() as con:
            rows = con.execute(sql, params).fetchall()

        if context_goal is not None:
            selector=Selector(context_goal)
            selector.scan_truncated=len(rows)>SCAN_LIMIT
            for row in rows[:SCAN_LIMIT]:
                try:
                    rec=self._record(row)
                except (ValueError,TypeError,OverflowError):
                    selector.scanned+=1
                    selector.reject("malformed")
                    continue
                selector.offer(rec)
            chosen,selection=selector.finish(limit)
            items=[{**rec,"retrieval_score":match["score"],"semantic_selection":match} for match,rec in chosen]
            # Native ancestry is observational, bounded, and never grants source access.
            with self._lock, self._connect() as con:
                for item in items:
                    item["native_lineage"]=native_lineage(con,item)
            confidence=sum(x["confidence"]*x["retrieval_score"] for x in items)/max(0.0001,sum(x["retrieval_score"] for x in items))
            return {"ok":True,"query":query,"items":items,"count":len(items),
                    "retrieval_confidence":round(_clamp(confidence),6),"kinds":sorted(wanted),
                    "context_relevance":relevance_receipt(selection["rejected"].get("scope",0),selection["rejected"].get("irrelevant",0),len(items)),
                    "semantic_selection":selection}

        ranked: list[tuple[float, dict[str, Any]]] = []
        scope_excluded = irrelevant_excluded = 0
        for row in rows:
            rec = self._record(row)
            if rec["kind"] not in wanted:
                continue
            if context_goal is not None:
                if not scope_allowed(rec):
                    scope_excluded += 1
                    continue
                if not objective_overlap(context_goal,rec):
                    irrelevant_excluded += 1
                    continue
            text_tokens = _tokens(rec["subject"] + " " + rec["content"] + " " + " ".join(rec["tags"]))
            if q_tokens:
                overlap = len(q_tokens & text_tokens)
                lexical = overlap / math.sqrt(max(1, len(q_tokens) * max(1, len(text_tokens))))
                exact_tag = 0.10 if any(tag in query.lower() for tag in rec["tags"]) else 0.0
            else:
                lexical = 0.0
                exact_tag = 0.0
            familiarity = min(0.08, math.log1p(rec["access_count"]) * 0.015)
            score = (
                lexical * 0.58
                + rec["importance"] * 0.16
                + rec["confidence"] * 0.13
                + rec["salience"] * 0.10
                + exact_tag
                + familiarity
            )
            if q_tokens and lexical == 0 and exact_tag == 0:
                score *= 0.35
            ranked.append((score, rec))
        ranked.sort(key=lambda item: (item[0], item[1]["updated_at"]), reverse=True)
        chosen = ranked[:limit]

        now = _now()
        if touch and chosen:
            with self._lock, self._connect() as con:
                for score, rec in chosen:
                    con.execute(
                        "UPDATE memories SET access_count=access_count+1,last_accessed_at=?,salience=MIN(1.0,salience+0.025),updated_at=? WHERE memory_id=?",
                        (now, now, rec["memory_id"]),
                    )
                    con.execute(
                        "INSERT INTO memory_events VALUES(?,?,?,?,?)",
                        (str(uuid.uuid4()), "RECALL", rec["memory_id"], json.dumps({"query": query[:500], "score": score}, sort_keys=True), now),
                    )
            self._pulse("working_memory", "retrieval", 0.72, "memory-query", {"query": query[:500], "matches": len(chosen)})
            self._pulse("retrieval", "working_memory", 0.76, "memory-return", {"matches": len(chosen)})

        items = []
        for score, rec in chosen:
            current = self.get(rec["memory_id"]) if touch else rec
            items.append({**(current or rec), "retrieval_score": round(score, 6)})
        confidence = 0.0 if not items else sum(x["confidence"] * x["retrieval_score"] for x in items) / max(0.0001, sum(x["retrieval_score"] for x in items))
        return {
            "ok": True,
            "query": query,
            "items": items,
            "count": len(items),
            "retrieval_confidence": round(_clamp(confidence), 6),
            "kinds": sorted(wanted),
            **({"context_relevance":relevance_receipt(scope_excluded,irrelevant_excluded,len(items))} if context_goal is not None else {}),
        }

    def relate(self, *, source_id: str, target_id: str, relation: str, weight: float = 0.7, evidence: str = "") -> dict[str, Any]:
        source_id = str(source_id or "").strip()
        target_id = str(target_id or "").strip()
        relation = str(relation or "related_to").strip().lower().replace(" ", "_")[:80]
        if not source_id or not target_id or source_id == target_id:
            raise ValueError("source_id and target_id must be different existing memories")
        weight = _clamp(weight)
        now = _now()
        with self._lock, self._connect() as con:
            if not con.execute("SELECT 1 FROM memories WHERE memory_id=?", (source_id,)).fetchone():
                raise ValueError("source memory not found")
            if not con.execute("SELECT 1 FROM memories WHERE memory_id=?", (target_id,)).fetchone():
                raise ValueError("target memory not found")
            con.execute(
                """INSERT INTO memory_links(source_id,target_id,relation,weight,evidence,created_at,updated_at)
                   VALUES(?,?,?,?,?,?,?)
                   ON CONFLICT(source_id,target_id,relation) DO UPDATE SET
                     weight=excluded.weight,evidence=excluded.evidence,updated_at=excluded.updated_at""",
                (source_id, target_id, relation, weight, str(evidence or "")[:3000], now, now),
            )
            con.execute(
                "INSERT INTO memory_events VALUES(?,?,?,?,?)",
                (str(uuid.uuid4()), "RELATE", source_id, json.dumps({"target_id": target_id, "relation": relation, "weight": weight}, sort_keys=True), now),
            )
        self._pulse("knowledge", "relational_memory" if getattr(self.fabric, "fabric_ids", set()) and "relational_memory" in self.fabric.fabric_ids else "knowledge", max(0.3, weight), "memory-link", {"source_id": source_id, "target_id": target_id, "relation": relation})
        return {"ok": True, "source_id": source_id, "target_id": target_id, "relation": relation, "weight": weight}

    def consolidate(self, memory_ids: Iterable[str] | None = None, *, mode: str = "deterministic") -> dict[str, Any]:
        ids = [str(x).strip() for x in (memory_ids or []) if str(x).strip()]
        with self._lock, self._connect() as con:
            if ids:
                placeholders = ",".join("?" for _ in ids[:24])
                rows = con.execute(f"SELECT * FROM memories WHERE memory_id IN ({placeholders}) AND status='active'", ids[:24]).fetchall()
            else:
                rows = con.execute(
                    "SELECT * FROM memories WHERE status='active' AND kind!='working' ORDER BY salience DESC,importance DESC,updated_at DESC LIMIT 8"
                ).fetchall()
        records = [self._record(row) for row in rows]
        if len(records) < 2:
            raise ValueError("consolidation requires at least two active memories")
        records.sort(key=lambda r: (r["importance"], r["salience"]), reverse=True)
        subject = "Consolidated: " + " · ".join(r["subject"][:80] for r in records[:4])
        pieces = [f"[{r['kind']}] {r['subject']}: {r['content']}" for r in records]
        content = "\n\n".join(pieces)[:30000]
        tags = _clean_tags(tag for rec in records for tag in rec["tags"])
        importance = _clamp(sum(r["importance"] for r in records) / len(records) + 0.08)
        confidence = _clamp(sum(r["confidence"] for r in records) / len(records))
        result = self.encode(
            kind="semantic",
            subject=subject,
            content=content,
            tags=[*tags, "consolidated"],
            importance=importance,
            confidence=confidence,
            source_kind="consolidation",
            source_ref=mode,
        )["memory"]
        for rec in records:
            self.relate(source_id=result["memory_id"], target_id=rec["memory_id"], relation="consolidated_from", weight=0.9, evidence="Deterministic Memory Fabric consolidation")
        run_id = str(uuid.uuid4())
        now = _now()
        with self._lock, self._connect() as con:
            con.execute(
                "INSERT INTO consolidation_runs VALUES(?,?,?,?,?)",
                (run_id, json.dumps([r["memory_id"] for r in records]), result["memory_id"], str(mode)[:80], now),
            )
            con.execute(
                "INSERT INTO memory_events VALUES(?,?,?,?,?)",
                (str(uuid.uuid4()), "CONSOLIDATE", result["memory_id"], json.dumps({"run_id": run_id, "source_count": len(records)}, sort_keys=True), now),
            )
        self._pulse("learning", "consolidation", 0.82, "memory-consolidate", {"run_id": run_id, "source_count": len(records)})
        self._pulse("consolidation", "semantic_memory", 0.88, "memory-store", {"memory_id": result["memory_id"]})
        return {"ok": True, "run_id": run_id, "source_count": len(records), "memory": result}

    def decay(self, *, factor: float = 0.92) -> dict[str, Any]:
        factor = max(0.50, min(0.999, float(factor)))
        now = _now()
        with self._lock, self._connect() as con:
            before = con.total_changes
            con.execute(
                "UPDATE memories SET salience=MAX(0.05,salience*?),updated_at=? WHERE status='active' AND kind!='working'",
                (factor, now),
            )
            changed = con.total_changes - before
            con.execute(
                "INSERT INTO memory_events VALUES(?,?,?,?,?)",
                (str(uuid.uuid4()), "DECAY", None, json.dumps({"factor": factor, "changed": changed}, sort_keys=True), now),
            )
        self._pulse("metacognition", "memory_decay" if getattr(self.fabric, "fabric_ids", set()) and "memory_decay" in self.fabric.fabric_ids else "retrieval", 0.35, "memory-decay", {"factor": factor, "changed": changed})
        return {"ok": True, "factor": factor, "changed": changed}

    def archive(self, memory_id: str) -> dict[str, Any]:
        memory_id = str(memory_id or "").strip()
        now = _now()
        with self._lock, self._connect() as con:
            cur = con.execute("UPDATE memories SET status='archived',updated_at=? WHERE memory_id=? AND status!='archived'", (now, memory_id))
            if cur.rowcount == 0:
                if not con.execute("SELECT 1 FROM memories WHERE memory_id=?", (memory_id,)).fetchone():
                    raise ValueError("memory not found")
            con.execute("INSERT INTO memory_events VALUES(?,?,?,?,?)", (str(uuid.uuid4()), "ARCHIVE", memory_id, "{}", now))
        return {"ok": True, "memory_id": memory_id, "status": "archived"}

    def links_for(self, memory_id: str) -> list[dict[str, Any]]:
        with self._lock, self._connect() as con:
            rows = con.execute(
                """SELECT * FROM memory_links WHERE source_id=? OR target_id=?
                   ORDER BY weight DESC,updated_at DESC LIMIT 100""",
                (str(memory_id), str(memory_id)),
            ).fetchall()
        return [dict(row) for row in rows]

    def health(self, *, deep: bool = False) -> dict[str, Any]:
        """Verify SQLite structure and immutable memory-content integrity."""
        check_pragma = "integrity_check" if deep else "quick_check"
        with self._lock, self._connect() as con:
            check_rows = [
                str(row[0])
                for row in con.execute(f"PRAGMA {check_pragma}").fetchall()
            ]
            fk_rows = [
                {
                    "table": str(row[0]),
                    "rowid": row[1],
                    "parent": str(row[2]),
                    "fkid": row[3],
                }
                for row in con.execute("PRAGMA foreign_key_check").fetchall()
            ]
            counts = {
                "memories": int(con.execute("SELECT COUNT(*) FROM memories").fetchone()[0]),
                "links": int(con.execute("SELECT COUNT(*) FROM memory_links").fetchone()[0]),
                "events": int(con.execute("SELECT COUNT(*) FROM memory_events").fetchone()[0]),
                "consolidations": int(con.execute("SELECT COUNT(*) FROM consolidation_runs").fetchone()[0]),
            }
            missing_hashes = int(
                con.execute(
                    """
                    SELECT COUNT(*) FROM memories
                    WHERE content_sha256 IS NULL OR length(content_sha256)<>64
                    """
                ).fetchone()[0]
            )
            mismatches: list[str] = []
            verified = 0
            if deep:
                for row in con.execute(
                    "SELECT memory_id,content,content_sha256 FROM memories"
                ).fetchall():
                    verified += 1
                    if str(row["content_sha256"] or "") != _content_sha256(row["content"]):
                        mismatches.append(str(row["memory_id"]))

        quick_ok = check_rows == ["ok"]
        healthy = quick_ok and not fk_rows and missing_hashes == 0 and not mismatches
        wal_path = Path(str(self.db_path) + "-wal")
        return {
            "ok": healthy,
            "schema": "MSC-MEMORY-DATABASE-HEALTH-1.0",
            "status": "healthy" if healthy else "failed",
            "check": check_pragma,
            "check_result": check_rows,
            "foreign_key_violations": fk_rows,
            "missing_content_hashes": missing_hashes,
            "content_hashes_verified": verified,
            "content_hash_mismatches": mismatches,
            "deep": bool(deep),
            "counts": counts,
            "storage": {
                "db_path": str(self.db_path),
                "db_size_bytes": int(self.db_path.stat().st_size) if self.db_path.is_file() else 0,
                "wal_size_bytes": int(wal_path.stat().st_size) if wal_path.is_file() else 0,
            },
            "invariants": {
                "content_hash_algorithm": "sha256",
                "decay_mutates_content": False,
                "archive_hard_deletes": False,
                "foreign_keys_enabled": True,
            },
        }

    def backup(self, *, label: str = "") -> dict[str, Any]:
        """Create and deeply verify an online SQLite backup inside Master-owned storage."""
        clean_label = _BACKUP_LABEL_RE.sub("-", str(label or "").strip()).strip("-._")[:80]
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S")
        suffix = f"-{clean_label}" if clean_label else ""
        backup_dir = self.db_path.parent / "backups" / "memory"
        backup_dir.mkdir(parents=True, exist_ok=True)
        backup_path = backup_dir / f"memory-fabric-{stamp}{suffix}-{uuid.uuid4().hex[:8]}.sqlite3"
        metadata_path = backup_path.with_suffix(".json")

        tables = (
            ("memories", "memories"),
            ("links", "memory_links"),
            ("events", "memory_events"),
            ("consolidations", "consolidation_runs"),
        )
        with self._lock:
            with self._connect() as source, sqlite3.connect(backup_path) as destination:
                source.backup(destination)
                source_counts = {
                    key: int(source.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0])
                    for key, table in tables
                }
                backup_counts = {
                    key: int(destination.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0])
                    for key, table in tables
                }
                check = [
                    str(row[0])
                    for row in destination.execute("PRAGMA quick_check").fetchall()
                ]
                foreign_keys = list(
                    destination.execute("PRAGMA foreign_key_check").fetchall()
                )
                content_hash_mismatches = [
                    str(row[0])
                    for row in destination.execute(
                        "SELECT memory_id,content,content_sha256 FROM memories"
                    ).fetchall()
                    if str(row[2] or "") != _content_sha256(row[1])
                ]

        counts_match = source_counts == backup_counts
        verified = (
            check == ["ok"]
            and not foreign_keys
            and counts_match
            and not content_hash_mismatches
        )
        sha256 = _file_sha256(backup_path)
        metadata = {
            "schema": "MSC-MEMORY-BACKUP-1.1",
            "created_at": _now(),
            "source_db": str(self.db_path),
            "backup_path": str(backup_path),
            "size_bytes": int(backup_path.stat().st_size),
            "sha256": sha256,
            "source_memory_count": source_counts["memories"],
            "backup_memory_count": backup_counts["memories"],
            "source_counts": source_counts,
            "backup_counts": backup_counts,
            "counts_match": counts_match,
            "quick_check": check,
            "foreign_key_violation_count": len(foreign_keys),
            "content_hash_mismatches": content_hash_mismatches,
            "verified": verified,
        }
        metadata_path.write_text(
            json.dumps(metadata, indent=2, sort_keys=True),
            encoding="utf-8",
        )
        if not verified:
            raise RuntimeError("memory backup verification failed")
        self._emit(
            "BACKUP_VERIFIED",
            None,
            {
                "backup_path": str(backup_path),
                "sha256": sha256,
                "counts": backup_counts,
            },
        )
        return {"ok": True, "backup": metadata, "metadata_path": str(metadata_path)}

    def state(self, *, limit: int = 40) -> dict[str, Any]:
        limit = max(1, min(200, int(limit)))
        with self._lock, self._connect() as con:
            kinds = {row["kind"]: row["n"] for row in con.execute("SELECT kind,COUNT(*) n FROM memories WHERE status='active' GROUP BY kind")}
            total = con.execute("SELECT COUNT(*) n FROM memories WHERE status='active'").fetchone()["n"]
            archived = con.execute("SELECT COUNT(*) n FROM memories WHERE status='archived'").fetchone()["n"]
            links = con.execute("SELECT COUNT(*) n FROM memory_links").fetchone()["n"]
            consolidations = con.execute("SELECT COUNT(*) n FROM consolidation_runs").fetchone()["n"]
            recent_rows = con.execute("SELECT * FROM memories ORDER BY updated_at DESC LIMIT ?", (limit,)).fetchall()
            event_rows = con.execute("SELECT * FROM memory_events ORDER BY created_at DESC LIMIT ?", (limit,)).fetchall()
            top_links = con.execute("SELECT * FROM memory_links ORDER BY weight DESC,updated_at DESC LIMIT 30").fetchall()
        return {
            "ok": True,
            "schema": SCHEMA,
            "summary": {
                "active": int(total),
                "archived": int(archived),
                "links": int(links),
                "consolidations": int(consolidations),
                "by_kind": {kind: int(kinds.get(kind, 0)) for kind in sorted(MEMORY_KINDS)},
            },
            "recent": [self._record(row) for row in recent_rows],
            "links": [dict(row) for row in top_links],
            "events": [
                {
                    **dict(row),
                    "payload": json.loads(row["payload_json"] or "{}"),
                }
                for row in event_rows
            ],
            "safety": {
                "external_execution": False,
                "downstream_database_access": False,
                "hard_delete_exposed": False,
                "decay_changes_salience_not_content": True,
                "content_integrity_hashes": True,
                "verified_sqlite_backup": True,
            },
        }
