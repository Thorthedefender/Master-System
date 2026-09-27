"""Authoritative Human Identity + Self-Validation store for MSC.

The store is deliberately append-oriented: observations, inferences, self reports,
third-party reports and corrections remain distinguishable with provenance.
Corrections never silently overwrite the original assertion.
"""
from __future__ import annotations

import datetime
import json
import re
import sqlite3
import uuid
from pathlib import Path
from typing import Any

from services.storage.msc_sqlite import durable_connect


EVIDENCE_CLASSES = {
    "observed",
    "inferred",
    "self_confirmed",
    "self_corrected",
    "first_person_self_attested",
    "third_party_reported",
    "documented_sourced",
    "historical",
    "conflicting_unresolved",
}
REVIEW_STATES = {"pending", "confirmed", "corrected", "partial", "outdated", "rejected"}
RELATIONSHIP_ROLES = {
    "self", "parent", "guardian", "caregiver", "household_member",
    "medical_contributor", "viewer",
}
PERMISSIONS = {"view", "add", "comment", "validate", "correct", "schedule", "upload", "share", "administer"}
AUTHORITY_MODES = {"self_controlled", "guardian_managed"}
MENTION_ROLES = {
    "subject", "participant", "sender", "recipient", "mentioned",
    "depicted", "author", "related", "uploader", "role_reference",
}
MENTION_STATUSES = {"unresolved", "resolved", "rejected"}


def now() -> str:
    return datetime.datetime.now(datetime.timezone.utc).isoformat()


def normalize_identity_reference(value: str) -> str:
    text = str(value or "").strip().casefold()
    text = re.sub(r"[^a-z0-9]+", " ", text)
    return " ".join(text.split())[:240]


class HumanIdentityStore:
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
                CREATE TABLE IF NOT EXISTS people (
                    person_id TEXT PRIMARY KEY,
                    display_name TEXT NOT NULL,
                    relationship_role TEXT NOT NULL,
                    authority_mode TEXT NOT NULL DEFAULT 'self_controlled',
                    status TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS assertions (
                    assertion_id TEXT PRIMARY KEY,
                    person_id TEXT NOT NULL,
                    subject_key TEXT NOT NULL,
                    value_json TEXT NOT NULL,
                    evidence_class TEXT NOT NULL,
                    source_actor TEXT NOT NULL,
                    source_ref TEXT,
                    confidence REAL NOT NULL,
                    review_state TEXT NOT NULL,
                    reviewed_by TEXT,
                    review_note TEXT,
                    supersedes_id TEXT,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    FOREIGN KEY(person_id) REFERENCES people(person_id),
                    FOREIGN KEY(supersedes_id) REFERENCES assertions(assertion_id)
                );
                CREATE INDEX IF NOT EXISTS idx_identity_assertions_person
                    ON assertions(person_id, created_at DESC);
                CREATE INDEX IF NOT EXISTS idx_identity_assertions_subject
                    ON assertions(person_id, subject_key, created_at DESC);
                CREATE INDEX IF NOT EXISTS idx_identity_assertions_review
                    ON assertions(review_state, created_at DESC);
                CREATE TABLE IF NOT EXISTS assertion_reviews (
                    review_id TEXT PRIMARY KEY,
                    assertion_id TEXT NOT NULL,
                    action TEXT NOT NULL,
                    reviewer TEXT NOT NULL,
                    note TEXT,
                    corrected_value_json TEXT,
                    created_at TEXT NOT NULL,
                    FOREIGN KEY(assertion_id) REFERENCES assertions(assertion_id)
                );
                CREATE INDEX IF NOT EXISTS idx_identity_reviews_assertion
                    ON assertion_reviews(assertion_id, created_at DESC);
                CREATE TABLE IF NOT EXISTS person_status_events (
                    status_event_id TEXT PRIMARY KEY,
                    person_id TEXT NOT NULL,
                    status TEXT NOT NULL,
                    actor TEXT NOT NULL,
                    note TEXT,
                    created_at TEXT NOT NULL,
                    FOREIGN KEY(person_id) REFERENCES people(person_id)
                );
                CREATE INDEX IF NOT EXISTS idx_identity_person_status
                    ON person_status_events(person_id, created_at DESC);
                CREATE TABLE IF NOT EXISTS relationships (
                    relationship_id TEXT PRIMARY KEY,
                    source_person_id TEXT NOT NULL,
                    target_person_id TEXT NOT NULL,
                    role TEXT NOT NULL,
                    permissions_json TEXT NOT NULL,
                    provenance TEXT NOT NULL,
                    status TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    FOREIGN KEY(source_person_id) REFERENCES people(person_id),
                    FOREIGN KEY(target_person_id) REFERENCES people(person_id)
                );
                CREATE INDEX IF NOT EXISTS idx_identity_relationship_source
                    ON relationships(source_person_id, target_person_id);
                CREATE INDEX IF NOT EXISTS idx_identity_relationship_target
                    ON relationships(target_person_id, source_person_id);

                CREATE TABLE IF NOT EXISTS person_aliases (
                    alias_id TEXT PRIMARY KEY,
                    person_id TEXT NOT NULL,
                    alias TEXT NOT NULL,
                    normalized_alias TEXT NOT NULL,
                    source TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    FOREIGN KEY(person_id) REFERENCES people(person_id) ON DELETE CASCADE,
                    UNIQUE(person_id, normalized_alias)
                );
                CREATE INDEX IF NOT EXISTS idx_identity_alias_normalized
                    ON person_aliases(normalized_alias, person_id);

                CREATE TABLE IF NOT EXISTS person_mentions (
                    mention_id TEXT PRIMARY KEY,
                    source_kind TEXT NOT NULL,
                    source_ref TEXT NOT NULL,
                    raw_text TEXT NOT NULL,
                    normalized_text TEXT NOT NULL,
                    relationship_role TEXT NOT NULL,
                    confidence REAL NOT NULL,
                    status TEXT NOT NULL,
                    resolved_person_id TEXT,
                    resolution_basis TEXT,
                    provenance_json TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    UNIQUE(source_kind, source_ref, normalized_text, relationship_role),
                    FOREIGN KEY(resolved_person_id) REFERENCES people(person_id)
                );
                CREATE INDEX IF NOT EXISTS idx_identity_mentions_status
                    ON person_mentions(status, updated_at DESC);
                CREATE INDEX IF NOT EXISTS idx_identity_mentions_normalized
                    ON person_mentions(normalized_text, status);

                CREATE TABLE IF NOT EXISTS person_mention_events (
                    event_id TEXT PRIMARY KEY,
                    mention_id TEXT NOT NULL,
                    event_type TEXT NOT NULL,
                    actor TEXT NOT NULL,
                    note TEXT NOT NULL,
                    payload_json TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    FOREIGN KEY(mention_id) REFERENCES person_mentions(mention_id) ON DELETE CASCADE
                );
                CREATE INDEX IF NOT EXISTS idx_identity_mention_events
                    ON person_mention_events(mention_id, created_at DESC);
                """
            )
            people_columns = {row["name"] for row in c.execute("PRAGMA table_info(people)").fetchall()}
            if "authority_mode" not in people_columns:
                c.execute("ALTER TABLE people ADD COLUMN authority_mode TEXT NOT NULL DEFAULT 'self_controlled'")

    @staticmethod
    def _json_value(raw: str) -> Any:
        try:
            return json.loads(raw)
        except Exception:
            return raw

    def _assertion_row(self, row: sqlite3.Row | None) -> dict[str, Any] | None:
        if row is None:
            return None
        item = dict(row)
        item["value"] = self._json_value(item.pop("value_json"))
        return item

    def _reviews_for(self, c: sqlite3.Connection, assertion_id: str) -> list[dict[str, Any]]:
        rows = c.execute(
            "SELECT * FROM assertion_reviews WHERE assertion_id=? ORDER BY created_at DESC, review_id DESC",
            (assertion_id,),
        ).fetchall()
        items = []
        for row in rows:
            item = dict(row)
            raw = item.pop("corrected_value_json")
            item["corrected_value"] = None if raw is None else self._json_value(raw)
            items.append(item)
        return items

    def add_alias(
        self,
        person_id: str,
        alias: str,
        *,
        source: str = "owner_declared",
    ) -> dict[str, Any]:
        alias = str(alias or "").strip()
        normalized = normalize_identity_reference(alias)
        source = str(source or "owner_declared").strip()[:120] or "owner_declared"
        if not alias or not normalized:
            raise ValueError("alias is required")
        ts = now()
        with self.connect() as c:
            if c.execute(
                "SELECT 1 FROM people WHERE person_id=?",
                (person_id,),
            ).fetchone() is None:
                raise KeyError(person_id)
            existing = c.execute(
                """
                SELECT * FROM person_aliases
                WHERE person_id=? AND normalized_alias=?
                """,
                (person_id, normalized),
            ).fetchone()
            if existing is not None:
                return dict(existing)
            alias_id = f"alias-{uuid.uuid4().hex}"
            c.execute(
                """
                INSERT INTO person_aliases(
                    alias_id,person_id,alias,normalized_alias,source,created_at
                ) VALUES(?,?,?,?,?,?)
                """,
                (alias_id, person_id, alias[:240], normalized, source, ts),
            )
            row = c.execute(
                "SELECT * FROM person_aliases WHERE alias_id=?",
                (alias_id,),
            ).fetchone()
        self.reconcile_mentions_for_reference(alias, actor="system")
        return dict(row)

    def aliases_for(self, person_id: str) -> list[dict[str, Any]]:
        with self.connect() as c:
            rows = c.execute(
                """
                SELECT * FROM person_aliases
                WHERE person_id=?
                ORDER BY lower(alias), alias_id
                """,
                (person_id,),
            ).fetchall()
        return [dict(row) for row in rows]

    def resolve_reference(self, reference: str) -> dict[str, Any]:
        raw = str(reference or "").strip()
        normalized = normalize_identity_reference(raw)
        if not raw or not normalized:
            return {
                "reference": raw,
                "normalized": normalized,
                "status": "unresolved",
                "matches": [],
            }
        with self.connect() as c:
            exact = c.execute(
                "SELECT person_id,display_name FROM people WHERE person_id=? AND status='active'",
                (raw,),
            ).fetchall()
            display = c.execute(
                """
                SELECT person_id,display_name FROM people
                WHERE status='active'
                  AND lower(trim(display_name))=lower(trim(?))
                """,
                (raw,),
            ).fetchall()
            aliases = c.execute(
                """
                SELECT p.person_id,p.display_name
                FROM person_aliases a
                JOIN people p ON p.person_id=a.person_id
                WHERE a.normalized_alias=? AND p.status='active'
                """,
                (normalized,),
            ).fetchall()
        match_map: dict[str, dict[str, Any]] = {}
        for basis, rows in (
            ("person_id", exact),
            ("display_name", display),
            ("alias", aliases),
        ):
            for row in rows:
                pid = str(row["person_id"])
                item = match_map.setdefault(
                    pid,
                    {
                        "person_id": pid,
                        "display_name": row["display_name"],
                        "match_basis": [],
                    },
                )
                if basis not in item["match_basis"]:
                    item["match_basis"].append(basis)
        matches = sorted(match_map.values(), key=lambda item: item["person_id"])
        status = "resolved" if len(matches) == 1 else "ambiguous" if len(matches) > 1 else "unresolved"
        return {
            "reference": raw,
            "normalized": normalized,
            "status": status,
            "matches": matches,
            "person_id": matches[0]["person_id"] if len(matches) == 1 else None,
        }

    @staticmethod
    def _mention_row(row: sqlite3.Row | None) -> dict[str, Any] | None:
        if row is None:
            return None
        item = dict(row)
        try:
            item["provenance"] = json.loads(item.pop("provenance_json") or "{}")
        except Exception:
            item["provenance"] = {}
        return item

    def register_mention(
        self,
        raw_text: str,
        *,
        source_kind: str,
        source_ref: str,
        relationship_role: str = "mentioned",
        confidence: float = 0.5,
        provenance: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        raw_text = str(raw_text or "").strip()
        source_kind = str(source_kind or "").strip().lower()
        source_ref = str(source_ref or "").strip()
        role = str(relationship_role or "mentioned").strip().lower()
        confidence = float(confidence)
        normalized = normalize_identity_reference(raw_text)
        if not raw_text or not normalized:
            raise ValueError("raw_text is required")
        if not source_kind or not source_ref:
            raise ValueError("source_kind and source_ref are required")
        if role not in MENTION_ROLES:
            raise ValueError("unsupported person mention role")
        if confidence < 0 or confidence > 1:
            raise ValueError("confidence must be between 0 and 1")

        resolution = self.resolve_reference(raw_text)
        resolved_person_id = (
            resolution.get("person_id")
            if resolution.get("status") == "resolved"
            else None
        )
        status = "resolved" if resolved_person_id else "unresolved"
        basis = None
        if resolved_person_id:
            match = (resolution.get("matches") or [{}])[0]
            basis = ",".join(match.get("match_basis") or []) or "exact"
        elif resolution.get("status") == "ambiguous":
            basis = "ambiguous_exact_reference"

        ts = now()
        with self.connect() as c:
            existing = c.execute(
                """
                SELECT * FROM person_mentions
                WHERE source_kind=? AND source_ref=?
                  AND normalized_text=? AND relationship_role=?
                """,
                (source_kind, source_ref, normalized, role),
            ).fetchone()
            if existing is not None:
                # Re-evaluate unresolved machine-registered mentions on replay.
                # Owner-rejected or owner-confirmed resolutions remain sticky.
                existing_basis = str(existing["resolution_basis"] or "")
                if (
                    str(existing["status"] or "") == "unresolved"
                    and existing_basis not in {"owner_confirmed", "owner_rejected"}
                    and resolved_person_id
                ):
                    c.execute(
                        """
                        UPDATE person_mentions
                        SET status='resolved',resolved_person_id=?,
                            resolution_basis=?,confidence=?,provenance_json=?,
                            updated_at=?
                        WHERE mention_id=?
                        """,
                        (
                            resolved_person_id,
                            basis or "exact",
                            confidence,
                            json.dumps(
                                provenance or {},
                                ensure_ascii=False,
                                sort_keys=True,
                            ),
                            ts,
                            existing["mention_id"],
                        ),
                    )
                    c.execute(
                        """
                        INSERT INTO person_mention_events(
                            event_id,mention_id,event_type,actor,note,payload_json,created_at
                        ) VALUES(?,?,?,?,?,?,?)
                        """,
                        (
                            f"mention-event-{uuid.uuid4().hex}",
                            existing["mention_id"],
                            "AUTO_RESOLVE_REPLAY",
                            "system",
                            "",
                            json.dumps(
                                {
                                    "person_id": resolved_person_id,
                                    "resolution_basis": basis or "exact",
                                },
                                sort_keys=True,
                            ),
                            ts,
                        ),
                    )
                    existing = c.execute(
                        "SELECT * FROM person_mentions WHERE mention_id=?",
                        (existing["mention_id"],),
                    ).fetchone()
                item = self._mention_row(existing) or {}
                return item
            mention_id = f"mention-{uuid.uuid4().hex}"
            c.execute(
                """
                INSERT INTO person_mentions(
                    mention_id,source_kind,source_ref,raw_text,normalized_text,
                    relationship_role,confidence,status,resolved_person_id,
                    resolution_basis,provenance_json,created_at,updated_at
                ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)
                """,
                (
                    mention_id,
                    source_kind,
                    source_ref,
                    raw_text[:240],
                    normalized,
                    role,
                    confidence,
                    status,
                    resolved_person_id,
                    basis,
                    json.dumps(provenance or {}, ensure_ascii=False, sort_keys=True),
                    ts,
                    ts,
                ),
            )
            c.execute(
                """
                INSERT INTO person_mention_events(
                    event_id,mention_id,event_type,actor,note,payload_json,created_at
                ) VALUES(?,?,?,?,?,?,?)
                """,
                (
                    f"mention-event-{uuid.uuid4().hex}",
                    mention_id,
                    "REGISTER",
                    "system",
                    "",
                    json.dumps(
                        {
                            "resolution_status": resolution.get("status"),
                            "resolved_person_id": resolved_person_id,
                        },
                        sort_keys=True,
                    ),
                    ts,
                ),
            )
            row = c.execute(
                "SELECT * FROM person_mentions WHERE mention_id=?",
                (mention_id,),
            ).fetchone()
        return self._mention_row(row) or {}

    def reconcile_mentions_for_reference(
        self,
        reference: str,
        *,
        actor: str = "system",
    ) -> list[dict[str, Any]]:
        """Re-evaluate unresolved mentions after a person/alias change.

        Only a unique exact person-id/display-name/alias match can resolve
        automatically. Ambiguous references remain unresolved for owner review.
        """
        raw = str(reference or "").strip()
        normalized = normalize_identity_reference(raw)
        if not raw or not normalized:
            return []
        resolution = self.resolve_reference(raw)
        if resolution.get("status") != "resolved" or not resolution.get("person_id"):
            return []

        person_id = str(resolution["person_id"])
        ts = now()
        changed: list[dict[str, Any]] = []
        with self.connect() as c:
            rows = c.execute(
                """
                SELECT * FROM person_mentions
                WHERE normalized_text=? AND status='unresolved'
                ORDER BY created_at,mention_id
                """,
                (normalized,),
            ).fetchall()
            for row in rows:
                basis = str(row["resolution_basis"] or "")
                if basis in {"owner_confirmed", "owner_rejected"}:
                    continue
                c.execute(
                    """
                    UPDATE person_mentions
                    SET status='resolved',resolved_person_id=?,
                        resolution_basis='auto_reconcile_exact',
                        updated_at=?
                    WHERE mention_id=?
                    """,
                    (person_id, ts, row["mention_id"]),
                )
                c.execute(
                    """
                    INSERT INTO person_mention_events(
                        event_id,mention_id,event_type,actor,note,payload_json,created_at
                    ) VALUES(?,?,?,?,?,?,?)
                    """,
                    (
                        f"mention-event-{uuid.uuid4().hex}",
                        row["mention_id"],
                        "AUTO_RESOLVE_REFERENCE_UPDATE",
                        str(actor or "system")[:200],
                        "",
                        json.dumps(
                            {
                                "person_id": person_id,
                                "reference": raw,
                            },
                            sort_keys=True,
                        ),
                        ts,
                    ),
                )
                updated = c.execute(
                    "SELECT * FROM person_mentions WHERE mention_id=?",
                    (row["mention_id"],),
                ).fetchone()
                if updated is not None:
                    changed.append(self._mention_row(updated) or {})
        return changed

    def resolve_mention(
        self,
        mention_id: str,
        person_id: str,
        *,
        actor: str,
        note: str = "",
    ) -> dict[str, Any]:
        actor = str(actor or "").strip()
        if not actor:
            raise ValueError("actor is required")
        ts = now()
        with self.connect() as c:
            if c.execute(
                "SELECT 1 FROM people WHERE person_id=? AND status='active'",
                (person_id,),
            ).fetchone() is None:
                raise KeyError(person_id)
            row = c.execute(
                "SELECT * FROM person_mentions WHERE mention_id=?",
                (mention_id,),
            ).fetchone()
            if row is None:
                raise KeyError(mention_id)
            c.execute(
                """
                UPDATE person_mentions
                SET status='resolved',resolved_person_id=?,
                    resolution_basis='owner_confirmed',updated_at=?
                WHERE mention_id=?
                """,
                (person_id, ts, mention_id),
            )
            c.execute(
                """
                INSERT INTO person_mention_events(
                    event_id,mention_id,event_type,actor,note,payload_json,created_at
                ) VALUES(?,?,?,?,?,?,?)
                """,
                (
                    f"mention-event-{uuid.uuid4().hex}",
                    mention_id,
                    "RESOLVE",
                    actor[:200],
                    str(note or "")[:4000],
                    json.dumps({"person_id": person_id}, sort_keys=True),
                    ts,
                ),
            )
            updated = c.execute(
                "SELECT * FROM person_mentions WHERE mention_id=?",
                (mention_id,),
            ).fetchone()
        return self._mention_row(updated) or {}

    def resolve_exact_mention_group(
        self,
        mention_id: str,
        person_id: str,
        *,
        actor: str,
        note: str = "",
    ) -> dict[str, Any]:
        """Resolve every unresolved mention with the seed's exact normalized text.

        This is an explicit owner action. It never performs fuzzy matching and
        never creates a person or alias implicitly.
        """
        actor = str(actor or "").strip()
        person_id = str(person_id or "").strip()
        if not actor:
            raise ValueError("actor is required")
        if not person_id:
            raise ValueError("person_id is required")
        ts = now()
        note_text = str(note or "")[:4000]
        with self.connect() as c:
            if c.execute(
                "SELECT 1 FROM people WHERE person_id=? AND status='active'",
                (person_id,),
            ).fetchone() is None:
                raise KeyError(person_id)
            seed = c.execute(
                "SELECT * FROM person_mentions WHERE mention_id=?",
                (mention_id,),
            ).fetchone()
            if seed is None:
                raise KeyError(mention_id)
            if str(seed["status"] or "") != "unresolved":
                raise ValueError(
                    "only an unresolved mention can seed an exact-group resolution"
                )
            normalized = str(seed["normalized_text"] or "").strip()
            if not normalized:
                raise ValueError("mention has no normalized identity reference")
            rows = c.execute(
                """
                SELECT * FROM person_mentions
                WHERE normalized_text=? AND status='unresolved'
                ORDER BY created_at,mention_id
                """,
                (normalized,),
            ).fetchall()
            resolved: list[dict[str, Any]] = []
            for row in rows:
                c.execute(
                    """
                    UPDATE person_mentions
                    SET status='resolved',resolved_person_id=?,
                        resolution_basis='owner_confirmed_exact_group',
                        updated_at=?
                    WHERE mention_id=?
                    """,
                    (person_id, ts, row["mention_id"]),
                )
                c.execute(
                    """
                    INSERT INTO person_mention_events(
                        event_id,mention_id,event_type,actor,note,payload_json,created_at
                    ) VALUES(?,?,?,?,?,?,?)
                    """,
                    (
                        f"mention-event-{uuid.uuid4().hex}",
                        row["mention_id"],
                        "RESOLVE_EXACT_GROUP",
                        actor[:200],
                        note_text,
                        json.dumps(
                            {
                                "person_id": person_id,
                                "seed_mention_id": mention_id,
                                "normalized_text": normalized,
                                "exact_match_only": True,
                            },
                            sort_keys=True,
                        ),
                        ts,
                    ),
                )
                updated = c.execute(
                    "SELECT * FROM person_mentions WHERE mention_id=?",
                    (row["mention_id"],),
                ).fetchone()
                if updated is not None:
                    resolved.append(self._mention_row(updated) or {})
        return {
            "mention": next(
                (
                    item for item in resolved
                    if item.get("mention_id") == mention_id
                ),
                {},
            ),
            "mentions": resolved,
            "resolved_count": len(resolved),
            "normalized_text": normalized,
            "person_id": person_id,
            "exact_match_only": True,
        }

    def create_person_from_mention(
        self,
        mention_id: str,
        *,
        actor: str,
        display_name: str | None = None,
        relationship_role: str = "household_member",
        authority_mode: str = "self_controlled",
        person_id: str | None = None,
        note: str = "",
    ) -> dict[str, Any]:
        """Create one canonical person from an unresolved mention and resolve it atomically."""
        actor = str(actor or "").strip()
        relationship_role = str(relationship_role or "").strip().lower()
        authority_mode = str(authority_mode or "self_controlled").strip().lower()
        if not actor:
            raise ValueError("actor is required")
        if not relationship_role:
            raise ValueError("relationship_role is required")
        if authority_mode not in AUTHORITY_MODES:
            raise ValueError("unsupported authority_mode")

        ts = now()
        with self.connect() as c:
            mention = c.execute(
                "SELECT * FROM person_mentions WHERE mention_id=?",
                (mention_id,),
            ).fetchone()
            if mention is None:
                raise KeyError(mention_id)
            if str(mention["status"] or "") != "unresolved":
                raise ValueError("only unresolved mentions can create a canonical person")

            chosen_name = str(display_name or mention["raw_text"] or "").strip()
            if not chosen_name:
                raise ValueError("display_name is required")
            pid = str(person_id or f"person-{uuid.uuid4().hex[:16]}").strip()
            if not pid or len(pid) > 120:
                raise ValueError("invalid person_id")
            if c.execute(
                "SELECT 1 FROM people WHERE person_id=?",
                (pid,),
            ).fetchone() is not None:
                raise ValueError("person_id already exists")

            c.execute(
                """
                INSERT INTO people(
                    person_id,display_name,relationship_role,authority_mode,
                    status,created_at,updated_at
                ) VALUES(?,?,?,?,?,?,?)
                """,
                (
                    pid,
                    chosen_name[:200],
                    relationship_role[:80],
                    authority_mode,
                    "active",
                    ts,
                    ts,
                ),
            )
            c.execute(
                """
                INSERT INTO person_status_events(
                    status_event_id,person_id,status,actor,note,created_at
                ) VALUES(?,?,?,?,?,?)
                """,
                (
                    f"person-status-{uuid.uuid4().hex}",
                    pid,
                    "active",
                    actor[:200],
                    (
                        str(note or "").strip()
                        or f"Created from unresolved mention {mention_id}"
                    )[:4000],
                    ts,
                ),
            )
            c.execute(
                """
                UPDATE person_mentions
                SET status='resolved',resolved_person_id=?,
                    resolution_basis='owner_created_person',updated_at=?
                WHERE mention_id=?
                """,
                (pid, ts, mention_id),
            )
            c.execute(
                """
                INSERT INTO person_mention_events(
                    event_id,mention_id,event_type,actor,note,payload_json,created_at
                ) VALUES(?,?,?,?,?,?,?)
                """,
                (
                    f"mention-event-{uuid.uuid4().hex}",
                    mention_id,
                    "CREATE_PERSON_AND_RESOLVE",
                    actor[:200],
                    str(note or "")[:4000],
                    json.dumps(
                        {
                            "person_id": pid,
                            "display_name": chosen_name[:200],
                            "relationship_role": relationship_role[:80],
                            "authority_mode": authority_mode,
                        },
                        sort_keys=True,
                    ),
                    ts,
                ),
            )
            updated_mention = c.execute(
                "SELECT * FROM person_mentions WHERE mention_id=?",
                (mention_id,),
            ).fetchone()

        # Re-evaluate other unresolved exact references only after the explicit
        # owner-created canonical record exists. Ambiguous references stay
        # unresolved because resolve_reference() never chooses among duplicates.
        self.reconcile_mentions_for_reference(chosen_name, actor=actor)
        self.reconcile_mentions_for_reference(pid, actor=actor)
        return {
            "person": self.get_person(pid),
            "mention": self._mention_row(updated_mention) or {},
        }

    def reject_mention(
        self,
        mention_id: str,
        *,
        actor: str,
        note: str = "",
    ) -> dict[str, Any]:
        actor = str(actor or "").strip()
        if not actor:
            raise ValueError("actor is required")
        ts = now()
        with self.connect() as c:
            row = c.execute(
                "SELECT * FROM person_mentions WHERE mention_id=?",
                (mention_id,),
            ).fetchone()
            if row is None:
                raise KeyError(mention_id)
            c.execute(
                """
                UPDATE person_mentions
                SET status='rejected',resolved_person_id=NULL,
                    resolution_basis='owner_rejected',updated_at=?
                WHERE mention_id=?
                """,
                (ts, mention_id),
            )
            c.execute(
                """
                INSERT INTO person_mention_events(
                    event_id,mention_id,event_type,actor,note,payload_json,created_at
                ) VALUES(?,?,?,?,?,?,?)
                """,
                (
                    f"mention-event-{uuid.uuid4().hex}",
                    mention_id,
                    "REJECT",
                    actor[:200],
                    str(note or "")[:4000],
                    "{}",
                    ts,
                ),
            )
            updated = c.execute(
                "SELECT * FROM person_mentions WHERE mention_id=?",
                (mention_id,),
            ).fetchone()
        return self._mention_row(updated) or {}

    def ingest_artifact_refs_for_normalized_mention(
        self,
        normalized_text: str,
    ) -> list[str]:
        normalized_text = str(normalized_text or "").strip()
        if not normalized_text:
            return []
        with self.connect() as c:
            rows = c.execute(
                """
                SELECT DISTINCT source_ref
                FROM person_mentions
                WHERE source_kind='ingest_artifact'
                  AND normalized_text=?
                  AND source_ref!=''
                ORDER BY source_ref
                """,
                (normalized_text,),
            ).fetchall()
        return [
            str(row["source_ref"])
            for row in rows
            if str(row["source_ref"] or "").strip()
        ]

    def mention_inventory(
        self,
        *,
        status: str | None = None,
        source_kind: str | None = None,
        limit: int = 100,
        offset: int = 0,
    ) -> dict[str, Any]:
        limit = max(1, min(int(limit), 500))
        offset = max(0, int(offset))
        clauses: list[str] = []
        args: list[Any] = []
        if status:
            value = str(status).strip().lower()
            if value not in MENTION_STATUSES:
                raise ValueError("unsupported person mention status")
            clauses.append("status=?")
            args.append(value)
        if source_kind:
            value = str(source_kind).strip().lower()
            if not value:
                raise ValueError("source_kind is required when supplied")
            clauses.append("source_kind=?")
            args.append(value)
        where = (" WHERE " + " AND ".join(clauses)) if clauses else ""
        with self.connect() as c:
            total = int(
                c.execute(
                    "SELECT COUNT(*) FROM person_mentions" + where,
                    tuple(args),
                ).fetchone()[0]
            )
            rows = c.execute(
                """
                SELECT * FROM person_mentions
                """
                + where
                + """
                ORDER BY
                    CASE status WHEN 'unresolved' THEN 0 ELSE 1 END,
                    updated_at DESC,mention_id DESC
                LIMIT ? OFFSET ?
                """,
                (*args, limit, offset),
            ).fetchall()
        items = [self._mention_row(row) or {} for row in rows]
        next_offset = offset + len(items)
        return {
            "ok": True,
            "schema": "MSC-HUMAN-IDENTITY-MENTION-INVENTORY-1.0",
            "total": total,
            "offset": offset,
            "limit": limit,
            "mentions": items,
            "next_offset": next_offset if next_offset < total else None,
            "complete": next_offset >= total,
            "status": str(status or "").strip().lower() or None,
            "source_kind": str(source_kind or "").strip().lower() or None,
        }

    def list_mentions(
        self,
        *,
        status: str | None = None,
        limit: int = 200,
    ) -> list[dict[str, Any]]:
        limit = max(1, min(int(limit), 10000))
        sql = "SELECT * FROM person_mentions"
        args: list[Any] = []
        if status:
            value = str(status).strip().lower()
            if value not in MENTION_STATUSES:
                raise ValueError("unsupported person mention status")
            sql += " WHERE status=?"
            args.append(value)
        sql += " ORDER BY updated_at DESC, mention_id DESC LIMIT ?"
        args.append(limit)
        with self.connect() as c:
            rows = c.execute(sql, tuple(args)).fetchall()
        return [self._mention_row(row) or {} for row in rows]

    def create_person(self, display_name: str, relationship_role: str = "household_member",
                      person_id: str | None = None,
                      authority_mode: str = "self_controlled") -> dict[str, Any]:
        display_name = str(display_name or "").strip()
        relationship_role = str(relationship_role or "").strip().lower()
        authority_mode = str(authority_mode or "self_controlled").strip().lower()
        if not display_name:
            raise ValueError("display_name is required")
        if not relationship_role:
            raise ValueError("relationship_role is required")
        if authority_mode not in AUTHORITY_MODES:
            raise ValueError("unsupported authority_mode")
        pid = str(person_id or f"person-{uuid.uuid4().hex[:16]}").strip()
        if not pid or len(pid) > 120:
            raise ValueError("invalid person_id")
        ts = now()
        with self.connect() as c:
            c.execute(
                "INSERT INTO people(person_id,display_name,relationship_role,authority_mode,status,created_at,updated_at) VALUES(?,?,?,?,?,?,?)",
                (pid, display_name[:200], relationship_role[:80], authority_mode, "active", ts, ts),
            )
        self.reconcile_mentions_for_reference(display_name, actor="system")
        self.reconcile_mentions_for_reference(pid, actor="system")
        return self.get_person(pid)

    def set_person_status(self, person_id: str, status: str, actor: str, note: str = "") -> dict[str, Any]:
        status = str(status or "").strip().lower()
        actor = str(actor or "").strip()
        if status not in {"active", "archived"}:
            raise ValueError("unsupported person status")
        if not actor:
            raise ValueError("actor is required")
        ts = now()
        with self.connect() as c:
            row = c.execute("SELECT 1 FROM people WHERE person_id=?", (person_id,)).fetchone()
            if row is None:
                raise KeyError(person_id)
            c.execute("UPDATE people SET status=?,updated_at=? WHERE person_id=?", (status, ts, person_id))
            c.execute(
                """
                INSERT INTO person_status_events(status_event_id,person_id,status,actor,note,created_at)
                VALUES(?,?,?,?,?,?)
                """,
                (f"person-status-{uuid.uuid4().hex}", person_id, status, actor[:200], str(note or "")[:4000], ts),
            )
        return self.get_person(person_id)

    def list_people(self) -> list[dict[str, Any]]:
        with self.connect() as c:
            people = [dict(r) for r in c.execute(
                """
                SELECT p.*,
                       COUNT(a.assertion_id) assertion_count,
                       SUM(CASE WHEN a.review_state='pending' THEN 1 ELSE 0 END) pending_review
                FROM people p
                LEFT JOIN assertions a ON a.person_id=p.person_id
                GROUP BY p.person_id
                ORDER BY lower(p.display_name), p.person_id
                """
            ).fetchall()]
        for item in people:
            item["assertion_count"] = int(item.get("assertion_count") or 0)
            item["pending_review"] = int(item.get("pending_review") or 0)
        return people

    def get_person(self, person_id: str) -> dict[str, Any]:
        with self.connect() as c:
            row = c.execute("SELECT * FROM people WHERE person_id=?", (person_id,)).fetchone()
            if row is None:
                raise KeyError(person_id)
            assertions = [
                self._assertion_row(r) for r in c.execute(
                    "SELECT * FROM assertions WHERE person_id=? ORDER BY created_at DESC, assertion_id DESC",
                    (person_id,),
                ).fetchall()
            ]
            for assertion in assertions:
                assertion["reviews"] = self._reviews_for(c, assertion["assertion_id"])
            rel_rows = c.execute(
                """
                SELECT * FROM relationships
                WHERE source_person_id=? OR target_person_id=?
                ORDER BY created_at DESC, relationship_id DESC
                """,
                (person_id, person_id),
            ).fetchall()
            status_events = [dict(r) for r in c.execute(
                "SELECT * FROM person_status_events WHERE person_id=? ORDER BY created_at DESC, status_event_id DESC",
                (person_id,),
            ).fetchall()]
            relationships = []
            for rel in rel_rows:
                item = dict(rel)
                item["permissions"] = json.loads(item.pop("permissions_json"))
                relationships.append(item)
        return {
            "person": dict(row),
            "aliases": self.aliases_for(person_id),
            "assertions": assertions,
            "relationships": relationships,
            "status_events": status_events,
        }

    def link_people(self, source_person_id: str, target_person_id: str, role: str,
                    permissions: list[str] | None = None, provenance: str = "owner_declared") -> dict[str, Any]:
        role = str(role or "").strip().lower()
        if role not in RELATIONSHIP_ROLES:
            raise ValueError("unsupported relationship role")
        if source_person_id == target_person_id and role != "self":
            raise ValueError("same-person relationships must use role=self")
        rights = sorted(set(str(x).strip().lower() for x in (permissions or ["view"]) if str(x).strip()))
        unknown = [x for x in rights if x not in PERMISSIONS]
        if unknown:
            raise ValueError("unsupported permission: " + ", ".join(unknown))
        if not rights:
            raise ValueError("at least one permission is required")
        provenance = str(provenance or "").strip()
        if not provenance:
            raise ValueError("provenance is required")
        with self.connect() as c:
            for pid in (source_person_id, target_person_id):
                if c.execute("SELECT 1 FROM people WHERE person_id=?", (pid,)).fetchone() is None:
                    raise KeyError(pid)
            rid = f"rel-{uuid.uuid4().hex}"
            ts = now()
            c.execute(
                """
                INSERT INTO relationships(
                    relationship_id,source_person_id,target_person_id,role,
                    permissions_json,provenance,status,created_at,updated_at
                ) VALUES(?,?,?,?,?,?,?,?,?)
                """,
                (rid, source_person_id, target_person_id, role,
                 json.dumps(rights), provenance[:400], "active", ts, ts),
            )
            row = c.execute("SELECT * FROM relationships WHERE relationship_id=?", (rid,)).fetchone()
        item = dict(row)
        item["permissions"] = json.loads(item.pop("permissions_json"))
        return item

    def access_for(self, actor_person_id: str, target_person_id: str) -> dict[str, Any]:
        actor = str(actor_person_id or "").strip()
        target = str(target_person_id or "").strip()
        if not actor or not target:
            raise ValueError("actor_person_id and target_person_id are required")
        with self.connect() as c:
            target_row = c.execute("SELECT * FROM people WHERE person_id=?", (target,)).fetchone()
            if target_row is None:
                raise KeyError(target)
            actor_row = c.execute("SELECT * FROM people WHERE person_id=?", (actor,)).fetchone()
            if actor_row is None:
                raise KeyError(actor)
            if actor == target:
                rights = sorted(PERMISSIONS)
                relationships = []
                relationship_roles = ["self"]
            else:
                rows = c.execute(
                    """
                    SELECT * FROM relationships
                    WHERE source_person_id=? AND target_person_id=? AND status='active'
                    ORDER BY created_at ASC,relationship_id ASC
                    """,
                    (actor, target),
                ).fetchall()
                relationships = []
                rights_set: set[str] = set()
                relationship_roles = []
                for row in rows:
                    item = dict(row)
                    permissions = json.loads(item.pop("permissions_json"))
                    item["permissions"] = permissions
                    relationships.append(item)
                    rights_set.update(str(x) for x in permissions)
                    relationship_roles.append(str(item["role"]))
                rights = sorted(rights_set)
        return {
            "ok": True,
            "actor_person_id": actor,
            "target_person_id": target,
            "target_authority_mode": target_row["authority_mode"],
            "permissions": rights,
            "relationship_roles": sorted(set(relationship_roles)),
            "relationships": relationships,
            "self_access": actor == target,
        }

    def can(self, actor_person_id: str, target_person_id: str, permission: str) -> bool:
        permission = str(permission or "").strip().lower()
        if permission not in PERMISSIONS:
            return False
        try:
            return permission in self.access_for(actor_person_id, target_person_id)["permissions"]
        except (KeyError, ValueError):
            return False

    def add_assertion(self, person_id: str, subject_key: str, value: Any,
                      evidence_class: str, source_actor: str,
                      source_ref: str | None = None, confidence: float = 0.7,
                      review_state: str | None = None,
                      supersedes_id: str | None = None) -> dict[str, Any]:
        subject_key = str(subject_key or "").strip()
        evidence_class = str(evidence_class or "").strip().lower()
        source_actor = str(source_actor or "").strip()
        if not subject_key:
            raise ValueError("subject_key is required")
        if evidence_class not in EVIDENCE_CLASSES:
            raise ValueError("unsupported evidence_class")
        if not source_actor:
            raise ValueError("source_actor is required")
        confidence = float(confidence)
        if confidence < 0 or confidence > 1:
            raise ValueError("confidence must be between 0 and 1")
        state = str(review_state or (
            "confirmed" if evidence_class in {"self_confirmed", "self_corrected", "first_person_self_attested"}
            else "pending"
        )).lower()
        if state not in REVIEW_STATES:
            raise ValueError("unsupported review_state")

        with self.connect() as c:
            if c.execute("SELECT 1 FROM people WHERE person_id=?", (person_id,)).fetchone() is None:
                raise KeyError(person_id)
            if supersedes_id and c.execute(
                "SELECT 1 FROM assertions WHERE assertion_id=? AND person_id=?",
                (supersedes_id, person_id),
            ).fetchone() is None:
                raise ValueError("supersedes_id must reference an assertion for the same person")
            aid = f"assert-{uuid.uuid4().hex}"
            ts = now()
            c.execute(
                """
                INSERT INTO assertions(
                    assertion_id,person_id,subject_key,value_json,evidence_class,
                    source_actor,source_ref,confidence,review_state,reviewed_by,
                    review_note,supersedes_id,created_at,updated_at
                ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                """,
                (
                    aid, person_id, subject_key,
                    json.dumps(value, ensure_ascii=False, sort_keys=True),
                    evidence_class, source_actor, source_ref,
                    confidence, state, None, None, supersedes_id, ts, ts,
                ),
            )
            row = c.execute("SELECT * FROM assertions WHERE assertion_id=?", (aid,)).fetchone()
        return self._assertion_row(row) or {}

    def review_assertion(self, assertion_id: str, action: str, reviewer: str,
                         note: str = "", corrected_value: Any = None,
                         correction_evidence_class: str = "self_corrected") -> dict[str, Any]:
        action = str(action or "").strip().lower()
        reviewer = str(reviewer or "").strip()
        if action not in {"confirmed", "corrected", "partial", "outdated", "rejected"}:
            raise ValueError("unsupported review action")
        if not reviewer:
            raise ValueError("reviewer is required")
        if action == "corrected" and corrected_value is None:
            raise ValueError("corrected_value is required when action=corrected")
        correction_evidence_class = str(correction_evidence_class or "self_corrected").strip().lower()
        if action == "corrected" and correction_evidence_class not in EVIDENCE_CLASSES:
            raise ValueError("unsupported correction_evidence_class")
        with self.connect() as c:
            row = c.execute("SELECT * FROM assertions WHERE assertion_id=?", (assertion_id,)).fetchone()
            if row is None:
                raise KeyError(assertion_id)
            ts = now()
            c.execute(
                "UPDATE assertions SET review_state=?,reviewed_by=?,review_note=?,updated_at=? WHERE assertion_id=?",
                (action, reviewer[:200], str(note or "")[:4000], ts, assertion_id),
            )
            c.execute(
                """
                INSERT INTO assertion_reviews(
                    review_id,assertion_id,action,reviewer,note,corrected_value_json,created_at
                ) VALUES(?,?,?,?,?,?,?)
                """,
                (
                    f"review-{uuid.uuid4().hex}", assertion_id, action, reviewer[:200],
                    str(note or "")[:4000],
                    json.dumps(corrected_value, ensure_ascii=False, sort_keys=True) if action == "corrected" else None,
                    ts,
                ),
            )
            original = self._assertion_row(row) or {}

        result = {"assertion": self.get_assertion(assertion_id)}
        if action == "corrected":
            correction = self.add_assertion(
                original["person_id"],
                original["subject_key"],
                corrected_value,
                correction_evidence_class,
                reviewer,
                source_ref=f"review:{assertion_id}",
                confidence=1.0,
                review_state="confirmed",
                supersedes_id=assertion_id,
            )
            result["correction"] = correction
        return result

    def resolved_profile(self, person_id: str) -> dict[str, Any]:
        """Return a transparent current-view projection without deleting evidence history."""
        data = self.get_person(person_id)
        grouped: dict[str, list[dict[str, Any]]] = {}
        for item in data["assertions"]:
            grouped.setdefault(item["subject_key"], []).append(item)

        evidence_weight = {
            "self_corrected": 100,
            "self_confirmed": 95,
            "first_person_self_attested": 90,
            "documented_sourced": 80,
            "observed": 70,
            "third_party_reported": 55,
            "inferred": 40,
            "historical": 10,
            "conflicting_unresolved": 0,
        }
        review_weight = {
            "confirmed": 20,
            "partial": -5,
            "pending": 0,
            "corrected": -1000,
            "outdated": -1000,
            "rejected": -1000,
        }
        resolved: dict[str, Any] = {}
        unresolved: list[dict[str, Any]] = []

        for subject, items in grouped.items():
            candidates = []
            for item in items:
                if item["evidence_class"] == "conflicting_unresolved":
                    unresolved.append(item)
                    continue
                if item["review_state"] in {"corrected", "outdated", "rejected"}:
                    continue
                score = (
                    evidence_weight.get(item["evidence_class"], 0)
                    + review_weight.get(item["review_state"], 0)
                    + float(item.get("confidence") or 0)
                )
                candidates.append((score, item))
            if not candidates:
                continue
            candidates.sort(key=lambda pair: (pair[0], pair[1]["created_at"], pair[1]["assertion_id"]), reverse=True)
            score, selected = candidates[0]
            resolved[subject] = {
                "value": selected["value"],
                "assertion_id": selected["assertion_id"],
                "evidence_class": selected["evidence_class"],
                "review_state": selected["review_state"],
                "confidence": selected["confidence"],
                "source_actor": selected["source_actor"],
                "source_ref": selected["source_ref"],
                "resolution_score": round(score, 4),
                "candidate_count": len(candidates),
            }

        return {
            "ok": True,
            "schema": "MSC-HUMAN-IDENTITY-PROFILE-1.0",
            "person": data["person"],
            "profile": resolved,
            "unresolved_conflicts": unresolved,
            "policy": {
                "projection_only": True,
                "history_preserved": True,
                "self_correction_precedes_inference": True,
                "rejected_outdated_and_superseded_excluded": True,
            },
        }

    def get_assertion(self, assertion_id: str) -> dict[str, Any]:
        with self.connect() as c:
            row = c.execute("SELECT * FROM assertions WHERE assertion_id=?", (assertion_id,)).fetchone()
            if row is None:
                raise KeyError(assertion_id)
            item = self._assertion_row(row) or {}
            item["reviews"] = self._reviews_for(c, assertion_id)
            return item

    def state(self) -> dict[str, Any]:
        people = self.list_people()
        with self.connect() as c:
            total = int(c.execute("SELECT COUNT(*) FROM assertions").fetchone()[0])
            pending = int(c.execute("SELECT COUNT(*) FROM assertions WHERE review_state='pending'").fetchone()[0])
            confirmed = int(c.execute("SELECT COUNT(*) FROM assertions WHERE review_state='confirmed'").fetchone()[0])
            conflicting = int(c.execute(
                "SELECT COUNT(*) FROM assertions WHERE evidence_class='conflicting_unresolved'"
            ).fetchone()[0])
            relationships = int(c.execute("SELECT COUNT(*) FROM relationships WHERE status='active'").fetchone()[0])
            reviews = int(c.execute("SELECT COUNT(*) FROM assertion_reviews").fetchone()[0])
            aliases = int(c.execute("SELECT COUNT(*) FROM person_aliases").fetchone()[0])
            mentions = int(c.execute("SELECT COUNT(*) FROM person_mentions").fetchone()[0])
            unresolved_mentions = int(c.execute(
                "SELECT COUNT(*) FROM person_mentions WHERE status='unresolved'"
            ).fetchone()[0])
            resolved_mentions = int(c.execute(
                "SELECT COUNT(*) FROM person_mentions WHERE status='resolved'"
            ).fetchone()[0])
            ingest_unresolved_mentions = int(c.execute(
                """
                SELECT COUNT(*) FROM person_mentions
                WHERE source_kind='ingest_artifact'
                  AND status='unresolved'
                """
            ).fetchone()[0])
        return {
            "ok": True,
            "schema": "MSC-HUMAN-IDENTITY-1.0",
            "summary": {
                "people": len(people),
                "assertions": total,
                "pending_review": pending,
                "confirmed": confirmed,
                "conflicting_unresolved": conflicting,
                "relationships": relationships,
                "reviews": reviews,
                "aliases": aliases,
                "mentions": mentions,
                "unresolved_mentions": unresolved_mentions,
                "resolved_mentions": resolved_mentions,
                "ingest_unresolved_mentions": ingest_unresolved_mentions,
            },
            "people": people,
            "mentions": self.list_mentions(limit=100),
            "mentions_window": {
                "returned": min(100, mentions),
                "total": mentions,
                "complete": mentions <= 100,
                "inventory_api": "/api/identity/mentions",
            },
            "evidence_classes": sorted(EVIDENCE_CLASSES),
            "review_states": sorted(REVIEW_STATES),
            "relationship_roles": sorted(RELATIONSHIP_ROLES),
            "permissions": sorted(PERMISSIONS),
            "authority_modes": sorted(AUTHORITY_MODES),
            "policy": {
                "append_only_corrections": True,
                "provenance_preserved": True,
                "review_history_append_only": True,
                "silent_overwrite": False,
                "first_person_internal_state_precedence": True,
                "relationship_permissions_explicit": True,
                "relationship_permissions_enforced_by_http_auth": True,
                "cross_person_first_person_claims_forbidden": True,
                "guardian_managed_profiles_explicit": True,
                "ingest_mentions_do_not_create_people": True,
                "exact_alias_or_display_resolution_only": True,
                "ambiguous_mentions_require_owner_resolution": True,
            },
        }
