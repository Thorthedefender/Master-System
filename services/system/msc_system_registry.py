"""Durable MSC System / Engine Registry.

Ingest may deterministically detect that an artifact looks like an engine,
generator, pipeline, configuration, module, prompt, or runtime definition.
Those detections enter this registry as provenance-linked candidates. A
candidate becomes confirmed only when the corresponding Learning observation
is explicitly approved by the owner.
"""
from __future__ import annotations

import json
import re
import uuid
from pathlib import Path
from typing import Any

from services.storage.msc_sqlite import durable_connect


SCHEMA = "MSC-SYSTEM-REGISTRY-1.1"
STATUSES = {"pending_owner_review", "confirmed", "rejected", "outdated"}
_KIND_PRIORITY = (
    "engine",
    "generator",
    "decoder",
    "processor",
    "pipeline",
    "workflow",
    "agent",
    "model",
    "prompt",
    "service",
    "module",
    "runtime",
    "build",
    "configuration",
)


def _slug(value: str) -> str:
    text = re.sub(r"[^a-z0-9]+", "-", str(value or "").casefold()).strip("-")
    return text[:240] or "system"


def _kind(signals: list[str]) -> str:
    clean = {str(value or "").strip().lower() for value in signals}
    for value in _KIND_PRIORITY:
        if value in clean:
            return value
    return "system"


class SystemRegistry:
    def __init__(self, db_path: str | Path):
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init()

    def connect(self):
        return durable_connect(self.db_path)

    def _init(self) -> None:
        with self.connect() as c:
            c.executescript(
                """
                CREATE TABLE IF NOT EXISTS system_definitions (
                    system_id TEXT PRIMARY KEY,
                    stable_key TEXT NOT NULL,
                    title TEXT NOT NULL,
                    system_kind TEXT NOT NULL,
                    source_project TEXT,
                    source_artifact_id TEXT NOT NULL,
                    source_sha256 TEXT NOT NULL,
                    relative_path TEXT NOT NULL,
                    learning_observation_id TEXT UNIQUE,
                    status TEXT NOT NULL,
                    definition_json TEXT NOT NULL,
                    provenance_json TEXT NOT NULL,
                    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    UNIQUE(source_artifact_id, source_sha256)
                );

                CREATE INDEX IF NOT EXISTS idx_system_registry_status
                ON system_definitions(status, updated_at DESC);

                CREATE INDEX IF NOT EXISTS idx_system_registry_stable
                ON system_definitions(stable_key, updated_at DESC);

                CREATE TABLE IF NOT EXISTS system_definition_events (
                    seq INTEGER PRIMARY KEY AUTOINCREMENT,
                    event_id TEXT NOT NULL UNIQUE,
                    system_id TEXT NOT NULL REFERENCES system_definitions(system_id) ON DELETE CASCADE,
                    event_type TEXT NOT NULL,
                    actor TEXT NOT NULL,
                    note TEXT NOT NULL,
                    payload_json TEXT NOT NULL,
                    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
                );

                CREATE INDEX IF NOT EXISTS idx_system_registry_events
                ON system_definition_events(system_id, seq DESC);
                """
            )
            columns = {
                str(row["name"])
                for row in c.execute("PRAGMA table_info(system_definitions)").fetchall()
            }
            if "activation_status" not in columns:
                c.execute(
                    "ALTER TABLE system_definitions ADD COLUMN activation_status TEXT NOT NULL DEFAULT 'inactive'"
                )
            if "activation_targets_json" not in columns:
                c.execute(
                    "ALTER TABLE system_definitions ADD COLUMN activation_targets_json TEXT NOT NULL DEFAULT '[]'"
                )

    @staticmethod
    def _decode(raw: str) -> Any:
        try:
            return json.loads(raw)
        except Exception:
            return {}

    def _row(self, row: Any) -> dict[str, Any] | None:
        if row is None:
            return None
        item = dict(row)
        item["definition"] = self._decode(item.pop("definition_json"))
        item["provenance"] = self._decode(item.pop("provenance_json"))
        raw_targets = item.pop("activation_targets_json", "[]")
        targets = self._decode(raw_targets)
        item["activation_targets"] = targets if isinstance(targets, list) else []
        item["activation_status"] = str(item.get("activation_status") or "inactive")
        safe_values = (
            item["definition"].get("safe_scalar_values")
            if isinstance(item.get("definition"), dict)
            and isinstance(item["definition"].get("safe_scalar_values"), dict)
            else {}
        )
        endpoint = next(
            (
                str(value).strip()
                for key, value in safe_values.items()
                if str(key).lower().endswith(("endpoint", "url"))
                and str(value or "").strip().startswith(("http://", "https://"))
            ),
            "",
        )
        item["executable_endpoint"] = endpoint or None
        item["runtime_status"] = (
            "endpoint_ready"
            if item["activation_status"] == "active" and endpoint
            else "active_definition"
            if item["activation_status"] == "active"
            else "inactive"
        )
        return item

    def register_candidate(
        self,
        *,
        source_project: str | None,
        source_artifact_id: str,
        source_sha256: str,
        relative_path: str,
        learning_observation_id: str,
        content_analysis: dict[str, Any],
    ) -> dict[str, Any]:
        artifact_id = str(source_artifact_id or "").strip()
        sha256 = str(source_sha256 or "").strip().lower()
        relative_path = str(relative_path or "").strip()
        observation_id = str(learning_observation_id or "").strip()
        if not artifact_id or not sha256 or not relative_path or not observation_id:
            raise ValueError(
                "source_artifact_id, source_sha256, relative_path, and learning_observation_id are required"
            )

        signals = sorted({
            str(value or "").strip().lower()
            for value in (content_analysis.get("system_signals") or [])
            if str(value or "").strip()
        })
        kind = _kind(signals)
        project = str(source_project or "").strip() or None
        stable_key = ":".join(
            part for part in (
                _slug(project or "unscoped"),
                _slug(relative_path),
            ) if part
        )
        structure = (
            content_analysis.get("structure")
            if isinstance(content_analysis.get("structure"), dict)
            else {}
        )
        symbols = (
            content_analysis.get("symbols")
            if isinstance(content_analysis.get("symbols"), dict)
            else {}
        )
        safe_values = (
            structure.get("safe_scalar_values")
            if isinstance(structure.get("safe_scalar_values"), dict)
            else {}
        )
        dependencies = sorted({
            str(value or "").strip()
            for value in (symbols.get("imports") or [])
            if str(value or "").strip()
        })[:250]
        title = (
            str(safe_values.get("engine.name") or safe_values.get("name") or "").strip()
            or Path(relative_path).stem
            or kind
        )[:280]
        definition = {
            "schema": SCHEMA,
            "kind": kind,
            "format": content_analysis.get("format"),
            "parser": content_analysis.get("parser"),
            "analysis_status": content_analysis.get("status"),
            "system_signals": signals,
            "top_level_keys": structure.get("top_level_keys") or [],
            "key_paths": structure.get("key_paths") or [],
            "safe_scalar_values": safe_values,
            "symbols": symbols,
            "dependencies": dependencies,
            "native_adapter_id": content_analysis.get("native_adapter_id"),
            "learning_thor_artifact_class": content_analysis.get(
                "learning_thor_artifact_class"
            ),
            "suggested_activation_targets": sorted({
                str(value or "").strip().lower()
                for value in (
                    content_analysis.get("suggested_activation_targets")
                    or []
                )
                if str(value or "").strip()
            }),
            "activation_requires_owner_confirmation": bool(
                content_analysis.get(
                    "activation_requires_owner_confirmation",
                    True,
                )
            ),
            "raw_source_embedded": False,
            "secrets_embedded": False,
        }
        provenance = {
            "source_project": project,
            "source_artifact_id": artifact_id,
            "source_sha256": sha256,
            "relative_path": relative_path,
            "learning_observation_id": observation_id,
            "native_adapter_id": content_analysis.get("native_adapter_id"),
            "owner_confirmation_required": True,
        }

        with self.connect() as c:
            existing = c.execute(
                """
                SELECT * FROM system_definitions
                WHERE source_artifact_id=? AND source_sha256=?
                """,
                (artifact_id, sha256),
            ).fetchone()
            if existing is not None:
                lifecycle_status = str(existing["status"] or "pending_owner_review")
                effective_observation_id = (
                    observation_id
                    if lifecycle_status == "pending_owner_review"
                    else str(existing["learning_observation_id"] or observation_id)
                )
                refreshed_provenance = dict(provenance)
                refreshed_provenance["learning_observation_id"] = effective_observation_id
                c.execute(
                    """
                    UPDATE system_definitions
                    SET stable_key=?, title=?, system_kind=?, source_project=?,
                        relative_path=?, learning_observation_id=?,
                        definition_json=?, provenance_json=?, updated_at=CURRENT_TIMESTAMP
                    WHERE system_id=?
                    """,
                    (
                        stable_key,
                        title,
                        kind,
                        project,
                        relative_path,
                        effective_observation_id,
                        json.dumps(definition, sort_keys=True, default=str),
                        json.dumps(refreshed_provenance, sort_keys=True, default=str),
                        existing["system_id"],
                    ),
                )
                refreshed = c.execute(
                    "SELECT * FROM system_definitions WHERE system_id=?",
                    (existing["system_id"],),
                ).fetchone()
                return self._row(refreshed) or {}

            system_id = "system-" + uuid.uuid4().hex
            c.execute(
                """
                INSERT INTO system_definitions(
                    system_id,stable_key,title,system_kind,source_project,
                    source_artifact_id,source_sha256,relative_path,
                    learning_observation_id,status,definition_json,provenance_json
                ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)
                """,
                (
                    system_id,
                    stable_key,
                    title,
                    kind,
                    project,
                    artifact_id,
                    sha256,
                    relative_path,
                    observation_id,
                    "pending_owner_review",
                    json.dumps(definition, sort_keys=True, default=str),
                    json.dumps(provenance, sort_keys=True, default=str),
                ),
            )
            c.execute(
                """
                INSERT INTO system_definition_events(
                    event_id,system_id,event_type,actor,note,payload_json
                ) VALUES(?,?,?,?,?,?)
                """,
                (
                    "system-event-" + uuid.uuid4().hex,
                    system_id,
                    "CANDIDATE_REGISTERED",
                    "msc-ingest-content-analysis-v1",
                    "",
                    json.dumps(
                        {
                            "learning_observation_id": observation_id,
                            "system_kind": kind,
                        },
                        sort_keys=True,
                    ),
                ),
            )
            row = c.execute(
                "SELECT * FROM system_definitions WHERE system_id=?",
                (system_id,),
            ).fetchone()
        return self._row(row) or {}

    def apply_learning_review(
        self,
        learning_observation_id: str,
        review_state: str,
        *,
        actor: str,
        note: str = "",
    ) -> dict[str, Any] | None:
        observation_id = str(learning_observation_id or "").strip()
        review_state = str(review_state or "").strip().lower()
        actor = str(actor or "").strip()[:200] or "owner"
        mapping = {
            "approved": "confirmed",
            "rejected": "rejected",
            "outdated": "outdated",
        }
        if review_state not in mapping:
            return None
        with self.connect() as c:
            row = c.execute(
                """
                SELECT * FROM system_definitions
                WHERE learning_observation_id=?
                """,
                (observation_id,),
            ).fetchone()
            if row is None:
                return None
            status = mapping[review_state]
            c.execute(
                """
                UPDATE system_definitions
                SET status=?,updated_at=CURRENT_TIMESTAMP
                WHERE system_id=?
                """,
                (status, row["system_id"]),
            )
            c.execute(
                """
                INSERT INTO system_definition_events(
                    event_id,system_id,event_type,actor,note,payload_json
                ) VALUES(?,?,?,?,?,?)
                """,
                (
                    "system-event-" + uuid.uuid4().hex,
                    row["system_id"],
                    "LEARNING_REVIEW_APPLIED",
                    actor,
                    str(note or "")[:4000],
                    json.dumps(
                        {
                            "learning_observation_id": observation_id,
                            "learning_review_state": review_state,
                            "registry_status": status,
                        },
                        sort_keys=True,
                    ),
                ),
            )
            updated = c.execute(
                "SELECT * FROM system_definitions WHERE system_id=?",
                (row["system_id"],),
            ).fetchone()
        return self._row(updated)


    def set_activation(
        self,
        system_id: str,
        *,
        active: bool,
        targets: list[str] | None = None,
        actor: str = "owner",
        note: str = "",
    ) -> dict[str, Any]:
        system_id = str(system_id or "").strip()
        clean_targets = sorted({
            str(value or "").strip().lower()
            for value in (targets or [])
            if str(value or "").strip()
        })
        allowed = {"ingest", "cognitive_fabrics", "learning", "memory", "world"}
        if any(value not in allowed for value in clean_targets):
            raise ValueError("unsupported system activation target")
        with self.connect() as c:
            row = c.execute(
                "SELECT * FROM system_definitions WHERE system_id=?",
                (system_id,),
            ).fetchone()
            if row is None:
                raise KeyError(system_id)
            if active and str(row["status"] or "") != "confirmed":
                raise ValueError("system must be confirmed before activation")
            status = "active" if active else "inactive"
            if active and not clean_targets:
                clean_targets = ["cognitive_fabrics"]
            c.execute(
                """
                UPDATE system_definitions
                SET activation_status=?, activation_targets_json=?, updated_at=CURRENT_TIMESTAMP
                WHERE system_id=?
                """,
                (status, json.dumps(clean_targets), system_id),
            )
            c.execute(
                """
                INSERT INTO system_definition_events(
                    event_id,system_id,event_type,actor,note,payload_json
                ) VALUES(?,?,?,?,?,?)
                """,
                (
                    "system-event-" + uuid.uuid4().hex,
                    system_id,
                    "SYSTEM_ACTIVATED" if active else "SYSTEM_DEACTIVATED",
                    str(actor or "owner")[:200],
                    str(note or "")[:4000],
                    json.dumps({"targets": clean_targets}, sort_keys=True),
                ),
            )
            updated = c.execute(
                "SELECT * FROM system_definitions WHERE system_id=?",
                (system_id,),
            ).fetchone()
        return self._row(updated) or {}

    def get(self, system_id: str) -> dict[str, Any]:
        with self.connect() as c:
            row = c.execute(
                "SELECT * FROM system_definitions WHERE system_id=?",
                (system_id,),
            ).fetchone()
            if row is None:
                raise KeyError(system_id)
            events = []
            for event in c.execute(
                """
                SELECT * FROM system_definition_events
                WHERE system_id=? ORDER BY seq DESC
                """,
                (system_id,),
            ).fetchall():
                item = dict(event)
                item["payload"] = self._decode(item.pop("payload_json"))
                events.append(item)
        result = self._row(row) or {}
        result["events"] = events
        return result

    def by_learning_observation(self, observation_id: str) -> dict[str, Any] | None:
        with self.connect() as c:
            row = c.execute(
                """
                SELECT * FROM system_definitions
                WHERE learning_observation_id=?
                """,
                (str(observation_id or "").strip(),),
            ).fetchone()
        return self._row(row)

    def state(self, *, limit: int = 200) -> dict[str, Any]:
        limit = max(1, min(int(limit), 2000))
        with self.connect() as c:
            rows = c.execute(
                """
                SELECT * FROM system_definitions
                ORDER BY updated_at DESC, system_id DESC
                LIMIT ?
                """,
                (limit,),
            ).fetchall()
            summary = {
                "systems": int(c.execute("SELECT COUNT(*) FROM system_definitions").fetchone()[0]),
                "pending_owner_review": int(c.execute(
                    "SELECT COUNT(*) FROM system_definitions WHERE status='pending_owner_review'"
                ).fetchone()[0]),
                "confirmed": int(c.execute(
                    "SELECT COUNT(*) FROM system_definitions WHERE status='confirmed'"
                ).fetchone()[0]),
                "rejected": int(c.execute(
                    "SELECT COUNT(*) FROM system_definitions WHERE status='rejected'"
                ).fetchone()[0]),
                "outdated": int(c.execute(
                    "SELECT COUNT(*) FROM system_definitions WHERE status='outdated'"
                ).fetchone()[0]),
                "active": int(c.execute(
                    "SELECT COUNT(*) FROM system_definitions WHERE activation_status='active'"
                ).fetchone()[0]),
            }
        return {
            "ok": True,
            "schema": SCHEMA,
            "summary": summary,
            "systems": [self._row(row) for row in rows],
            "policy": {
                "ingest_candidates_require_owner_learning_review": True,
                "raw_source_embedded": False,
                "secret_values_embedded": False,
                "review_history_append_only": True,
            },
        }
