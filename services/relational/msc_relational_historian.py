"""Historian / Pattern Engine for MSC Relational Calibration.

The Historian queries persisted source-grounded episodes. It does not create
new evidence and it does not infer hidden state. Independence, controls,
contradictions, regime match, coverage, and sampling concentration are explicit.
"""
from __future__ import annotations

import hashlib
import json
import uuid
from collections import Counter, defaultdict
from typing import Any

from services.relational.msc_relational_calibration_store import RelationalCalibrationStore, now


CONTROL_ROLES = {
    "case",
    "negative_control",
    "contradictory",
    "neutral_control",
    "unknown",
}

LATE_EVIDENCE_ADDENDUM_SCHEMA = "MSC-RELATIONAL-LATE-EVIDENCE-ADDENDUM-1.0"
LATE_EVIDENCE_ADDENDUM_ERROR = "MSC-RC-LATE-EVIDENCE-ADDENDUM-001"


def _decode(raw: str | None, default: Any) -> Any:
    if raw is None:
        return default
    try:
        return json.loads(raw)
    except Exception:
        return default


def _json(value: Any) -> str:
    return json.dumps(value, sort_keys=True, ensure_ascii=False, default=str)


class RelationalHistorian:
    def __init__(self, store: RelationalCalibrationStore):
        self.store = store
        self._init_tables()

    def _init_tables(self) -> None:
        with self.store.connect() as c:
            c.executescript(
                """
                CREATE TABLE IF NOT EXISTS relational_episode_annotations (
                    annotation_id TEXT PRIMARY KEY,
                    relation_id TEXT NOT NULL,
                    episode_id TEXT NOT NULL,
                    version INTEGER NOT NULL,
                    active INTEGER NOT NULL,
                    context_regime TEXT NOT NULL,
                    domains_json TEXT NOT NULL,
                    control_role TEXT NOT NULL,
                    independence_key TEXT NOT NULL,
                    sampling_frame TEXT,
                    source_decision_id TEXT,
                    note TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    UNIQUE(relation_id,episode_id,version)
                );
                CREATE INDEX IF NOT EXISTS idx_rel_episode_annotation_active
                    ON relational_episode_annotations(
                        relation_id,active,context_regime,control_role
                    );

                CREATE TABLE IF NOT EXISTS relational_late_evidence_addenda (
                    addendum_id TEXT PRIMARY KEY,
                    relation_id TEXT NOT NULL,
                    close_date TEXT NOT NULL,
                    version INTEGER NOT NULL,
                    active INTEGER NOT NULL,
                    prior_addendum_id TEXT,
                    formal_freeze_id TEXT NOT NULL,
                    formal_freeze_sha256 TEXT NOT NULL,
                    formal_close_id TEXT NOT NULL,
                    frozen_source_horizon_sequence INTEGER NOT NULL,
                    new_evidence_event_id TEXT NOT NULL,
                    evidence_event_ids_json TEXT NOT NULL,
                    latest_ingest_sequence INTEGER NOT NULL,
                    status TEXT NOT NULL,
                    addendum_sha256 TEXT NOT NULL,
                    note TEXT NOT NULL,
                    metadata_json TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    UNIQUE(relation_id,close_date,version),
                    UNIQUE(relation_id,close_date,new_evidence_event_id)
                );
                CREATE INDEX IF NOT EXISTS idx_rel_late_evidence_addenda
                    ON relational_late_evidence_addenda(
                        relation_id,close_date,active,version DESC
                    );
                """
            )

    def annotate_episode(
        self,
        *,
        relation_id: str,
        episode_id: str,
        context_regime: str,
        domains: list[str] | None = None,
        control_role: str = "unknown",
        independence_key: str | None = None,
        sampling_frame: str | None = None,
        source_decision_id: str | None = None,
        note: str = "",
        actor: str = "owner",
    ) -> dict[str, Any]:
        relation_id = str(relation_id or "").strip()
        episode_id = str(episode_id or "").strip()
        context_regime = str(context_regime or "unknown").strip().lower()
        control_role = str(control_role or "unknown").strip().lower()
        if control_role not in CONTROL_ROLES:
            raise ValueError("unsupported control_role")
        if not relation_id or not episode_id:
            raise ValueError("relation_id and episode_id are required")
        clean_domains = sorted(
            {
                str(value or "").strip().lower()
                for value in (domains or [])
                if str(value or "").strip()
            }
        )
        with self.store.connect() as c:
            exists = c.execute(
                """
                SELECT 1 FROM evidence_events
                WHERE relation_id=? AND episode_id=?
                LIMIT 1
                """,
                (relation_id, episode_id),
            ).fetchone()
            if exists is None:
                raise KeyError(episode_id)
            current = c.execute(
                """
                SELECT MAX(version) AS version
                FROM relational_episode_annotations
                WHERE relation_id=? AND episode_id=?
                """,
                (relation_id, episode_id),
            ).fetchone()
            version = int(current["version"] or 0) + 1
            c.execute(
                """
                UPDATE relational_episode_annotations
                SET active=0
                WHERE relation_id=? AND episode_id=? AND active=1
                """,
                (relation_id, episode_id),
            )
            annotation_id = "rel-hist-" + uuid.uuid4().hex
            c.execute(
                """
                INSERT INTO relational_episode_annotations(
                    annotation_id,relation_id,episode_id,version,active,
                    context_regime,domains_json,control_role,independence_key,
                    sampling_frame,source_decision_id,note,created_at
                ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)
                """,
                (
                    annotation_id,
                    relation_id,
                    episode_id,
                    version,
                    1,
                    context_regime,
                    _json(clean_domains),
                    control_role,
                    str(independence_key or episode_id).strip(),
                    str(sampling_frame or "").strip() or None,
                    str(source_decision_id or "").strip() or None,
                    str(note or "").strip()[:8000],
                    now(),
                ),
            )
            self.store._audit(
                c,
                relation_id,
                "HISTORIAN_EPISODE_ANNOTATED",
                "historian_episode",
                annotation_id,
                actor=actor,
                payload={
                    "episode_id": episode_id,
                    "version": version,
                    "context_regime": context_regime,
                    "control_role": control_role,
                    "independence_key": str(independence_key or episode_id).strip(),
                },
            )
            row = c.execute(
                """
                SELECT * FROM relational_episode_annotations
                WHERE annotation_id=?
                """,
                (annotation_id,),
            ).fetchone()
        return self._annotation(row)

    @staticmethod
    def _annotation(row) -> dict[str, Any]:
        item = dict(row)
        item["active"] = bool(item["active"])
        item["domains"] = _decode(item.pop("domains_json"), [])
        return item

    def _episode_rows(
        self,
        relation_id: str,
        *,
        runtime_eligible_only: bool = False,
    ) -> tuple[list[Any], list[Any], list[Any]]:
        with self.store.connect() as c:
            event_where = (
                "WHERE relation_id=? AND runtime_eligible=1"
                if runtime_eligible_only
                else "WHERE relation_id=?"
            )
            events = c.execute(
                f"""
                SELECT * FROM evidence_events
                {event_where}
                ORDER BY event_time,ingest_sequence
                """,
                (relation_id,),
            ).fetchall()
            actions = c.execute(
                """
                SELECT * FROM action_observations
                WHERE relation_id=?
                ORDER BY created_at
                """,
                (relation_id,),
            ).fetchall()
            annotations = c.execute(
                """
                SELECT * FROM relational_episode_annotations
                WHERE relation_id=? AND active=1
                ORDER BY created_at
                """,
                (relation_id,),
            ).fetchall()
        return list(events), list(actions), list(annotations)

    @staticmethod
    def _coverage_summary(events: list[Any]) -> dict[str, Any]:
        keys: Counter[str] = Counter()
        known: Counter[str] = Counter()
        for row in events:
            coverage = _decode(row["coverage_json"], {})
            if not isinstance(coverage, dict):
                continue
            for key, value in coverage.items():
                keys[str(key)] += 1
                if value not in (None, "", "unknown", False):
                    known[str(key)] += 1
        return {
            key: {
                "reported_in_events": int(keys[key]),
                "known_or_present": int(known[key]),
            }
            for key in sorted(keys)
        }

    @staticmethod
    def _late_addendum_item(row) -> dict[str, Any]:
        item = dict(row)
        item["active"] = bool(item["active"])
        item["evidence_event_ids"] = _decode(
            item.pop("evidence_event_ids_json"), []
        )
        item["metadata"] = _decode(item.pop("metadata_json"), {})
        item["schema"] = LATE_EVIDENCE_ADDENDUM_SCHEMA
        item["owner"] = "LateEvidenceHandler"
        return item

    @staticmethod
    def _late_addendum_core(
        *,
        addendum_id: str,
        relation_id: str,
        close_date: str,
        version: int,
        prior_addendum_id: str | None,
        formal_freeze_id: str,
        formal_freeze_sha256: str,
        formal_close_id: str,
        frozen_source_horizon_sequence: int,
        new_evidence_event_id: str,
        evidence_event_ids: list[str],
        latest_ingest_sequence: int,
    ) -> dict[str, Any]:
        return {
            "schema": LATE_EVIDENCE_ADDENDUM_SCHEMA,
            "owner": "LateEvidenceHandler",
            "addendum_id": addendum_id,
            "relation_id": relation_id,
            "close_date": close_date,
            "version": int(version),
            "prior_addendum_id": prior_addendum_id,
            "formal_freeze_id": formal_freeze_id,
            "formal_freeze_sha256": formal_freeze_sha256,
            "formal_close_id": formal_close_id,
            "frozen_source_horizon_sequence":
                int(frozen_source_horizon_sequence),
            "new_evidence_event_id": new_evidence_event_id,
            "evidence_event_ids": list(evidence_event_ids),
            "latest_ingest_sequence": int(latest_ingest_sequence),
            "status": "HISTORICAL_ADDENDUM",
            "policy": {
                "formal_history_rewritten": False,
                "frozen_source_horizon_rewritten": False,
                "source_evidence_mutated": False,
                "runtime_eligibility_changed": False,
                "reanalysis_performed": False,
                "historical_reconstruction_performed": False,
            },
        }

    def list_late_evidence_addenda(
        self,
        relation_id: str,
        *,
        close_date: str | None = None,
        active_only: bool = False,
        limit: int = 200,
    ) -> list[dict[str, Any]]:
        self.store.get_relation(relation_id)
        where = ["relation_id=?"]
        args: list[Any] = [str(relation_id).strip()]
        if close_date:
            where.append("close_date=?")
            args.append(str(close_date).strip())
        if active_only:
            where.append("active=1")
        args.append(max(1, min(1000, int(limit))))
        with self.store.connect() as c:
            rows = c.execute(
                f"""
                SELECT * FROM relational_late_evidence_addenda
                WHERE {" AND ".join(where)}
                ORDER BY close_date DESC,version DESC
                LIMIT ?
                """,
                tuple(args),
            ).fetchall()
        return [self._late_addendum_item(row) for row in rows]

    def record_late_evidence_addendum(
        self,
        *,
        relation_id: str,
        close_date: str,
        evidence_event_id: str,
        note: str = "",
        actor: str = "system",
    ) -> dict[str, Any]:
        relation_id = str(relation_id or "").strip()
        close_date = str(close_date or "").strip()
        evidence_event_id = str(evidence_event_id or "").strip()
        if not relation_id or not close_date or not evidence_event_id:
            raise ValueError(
                "relation_id, close_date and evidence_event_id are required"
            )
        self.store.get_relation(relation_id)

        with self.store.connect() as c:
            freeze_store = c.execute(
                """
                SELECT 1 FROM sqlite_master
                WHERE type='table'
                  AND name='relational_formal_eod_freezes'
                """
            ).fetchone()
            if freeze_store is None:
                raise ValueError(
                    LATE_EVIDENCE_ADDENDUM_ERROR
                    + ": formal EOD freeze store unavailable"
                )
            freeze = c.execute(
                """
                SELECT * FROM relational_formal_eod_freezes
                WHERE relation_id=? AND close_date=?
                """,
                (relation_id, close_date),
            ).fetchone()
            if freeze is None:
                raise ValueError(
                    LATE_EVIDENCE_ADDENDUM_ERROR
                    + ": frozen formal close required"
                )
            event = c.execute(
                """
                SELECT * FROM evidence_events
                WHERE event_id=?
                """,
                (evidence_event_id,),
            ).fetchone()
            if event is None:
                raise KeyError(evidence_event_id)
            if str(event["relation_id"]) != relation_id:
                raise ValueError(
                    LATE_EVIDENCE_ADDENDUM_ERROR
                    + ": evidence belongs to another relation"
                )

            freeze_metadata = _decode(
                freeze["metadata_json"], {}
            )
            if (
                str(freeze["status"]) != "FROZEN"
                or freeze_metadata.get(
                    "later_recovered_same_day_evidence"
                )
                != "historical_addendum_only"
                or freeze_metadata.get(
                    "formal_close_is_immutable"
                )
                is not True
            ):
                raise ValueError(
                    LATE_EVIDENCE_ADDENDUM_ERROR
                    + ": formal freeze does not authorize addendum-only handling"
                )

            frozen_horizon = int(
                freeze["source_horizon_sequence"]
            )
            event_sequence = int(event["ingest_sequence"])
            if event_sequence <= frozen_horizon:
                raise ValueError(
                    LATE_EVIDENCE_ADDENDUM_ERROR
                    + ": evidence was already inside the frozen source horizon"
                )
            if str(event["event_time"])[:10] != close_date:
                raise ValueError(
                    LATE_EVIDENCE_ADDENDUM_ERROR
                    + ": late evidence must belong to the frozen local date"
                )

            duplicate = c.execute(
                """
                SELECT 1 FROM relational_late_evidence_addenda
                WHERE relation_id=? AND close_date=?
                  AND new_evidence_event_id=?
                """,
                (relation_id, close_date, evidence_event_id),
            ).fetchone()
            current = c.execute(
                """
                SELECT * FROM relational_late_evidence_addenda
                WHERE relation_id=? AND close_date=? AND active=1
                ORDER BY version DESC LIMIT 1
                """,
                (relation_id, close_date),
            ).fetchone()
            if duplicate is not None:
                if current is None:
                    raise RuntimeError(
                        LATE_EVIDENCE_ADDENDUM_ERROR
                        + ": addendum lineage has no active version"
                    )
                item = self._late_addendum_item(current)
                item["deduplicated"] = True
                return item

            prior_ids = (
                _decode(current["evidence_event_ids_json"], [])
                if current is not None
                else []
            )
            if evidence_event_id in prior_ids:
                item = self._late_addendum_item(current)
                item["deduplicated"] = True
                return item
            evidence_event_ids = [
                *[str(value) for value in prior_ids],
                evidence_event_id,
            ]
            version = (
                int(current["version"]) + 1
                if current is not None
                else 1
            )
            prior_addendum_id = (
                str(current["addendum_id"])
                if current is not None
                else None
            )
            latest_ingest_sequence = max(
                [
                    int(current["latest_ingest_sequence"])
                    if current is not None
                    else frozen_horizon,
                    event_sequence,
                ]
            )
            addendum_id = "rel-late-addendum-" + uuid.uuid4().hex
            core = self._late_addendum_core(
                addendum_id=addendum_id,
                relation_id=relation_id,
                close_date=close_date,
                version=version,
                prior_addendum_id=prior_addendum_id,
                formal_freeze_id=str(freeze["freeze_id"]),
                formal_freeze_sha256=str(
                    freeze["freeze_sha256"]
                ),
                formal_close_id=str(freeze["close_id"]),
                frozen_source_horizon_sequence=frozen_horizon,
                new_evidence_event_id=evidence_event_id,
                evidence_event_ids=evidence_event_ids,
                latest_ingest_sequence=latest_ingest_sequence,
            )
            addendum_sha256 = hashlib.sha256(
                _json(core).encode("utf-8")
            ).hexdigest()
            metadata = {
                "source_architecture": "RC7 bitemporal architecture",
                "source_capability": "CAP-046",
                "late_event_time": str(event["event_time"]),
                "late_available_to_engine_at":
                    str(event["available_to_engine_at"]),
                "late_ingested_at": str(event["ingested_at"]),
                "late_event_origin": str(event["event_origin"]),
                "late_event_runtime_eligible":
                    bool(event["runtime_eligible"]),
                "baseline_freeze_status": str(freeze["status"]),
                "formal_history_rewritten": False,
                "frozen_source_horizon_rewritten": False,
                "source_evidence_mutated": False,
                "runtime_eligibility_changed": False,
                "reanalysis_performed": False,
                "historical_reconstruction_performed": False,
                "historical_reconstruction_owner":
                    "transaction 86 / Late History Handler",
            }
            created_at = now()
            if current is not None:
                c.execute(
                    """
                    UPDATE relational_late_evidence_addenda
                    SET active=0
                    WHERE addendum_id=? AND active=1
                    """,
                    (prior_addendum_id,),
                )
            c.execute(
                """
                INSERT INTO relational_late_evidence_addenda(
                    addendum_id,relation_id,close_date,version,active,
                    prior_addendum_id,formal_freeze_id,
                    formal_freeze_sha256,formal_close_id,
                    frozen_source_horizon_sequence,
                    new_evidence_event_id,evidence_event_ids_json,
                    latest_ingest_sequence,status,addendum_sha256,
                    note,metadata_json,created_at
                ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                """,
                (
                    addendum_id,
                    relation_id,
                    close_date,
                    version,
                    1,
                    prior_addendum_id,
                    str(freeze["freeze_id"]),
                    str(freeze["freeze_sha256"]),
                    str(freeze["close_id"]),
                    frozen_horizon,
                    evidence_event_id,
                    _json(evidence_event_ids),
                    latest_ingest_sequence,
                    "HISTORICAL_ADDENDUM",
                    addendum_sha256,
                    str(note or "").strip()[:8000],
                    _json(metadata),
                    created_at,
                ),
            )
            self.store._audit(
                c,
                relation_id,
                "HISTORIAN_LATE_EVIDENCE_ADDENDUM_RECORDED",
                "historian_late_evidence_addendum",
                addendum_id,
                actor=actor,
                payload={
                    "close_date": close_date,
                    "version": version,
                    "formal_freeze_id": str(
                        freeze["freeze_id"]
                    ),
                    "frozen_source_horizon_sequence":
                        frozen_horizon,
                    "new_evidence_event_id": evidence_event_id,
                    "new_evidence_ingest_sequence":
                        event_sequence,
                    "formal_history_rewritten": False,
                },
            )
            row = c.execute(
                """
                SELECT * FROM relational_late_evidence_addenda
                WHERE addendum_id=?
                """,
                (addendum_id,),
            ).fetchone()

        item = self._late_addendum_item(row)
        verification = self.verify_late_evidence_addendum(
            addendum_id
        )
        if not verification["ok"]:
            raise RuntimeError(
                LATE_EVIDENCE_ADDENDUM_ERROR
                + ": addendum readback verification failed"
            )
        item["deduplicated"] = False
        item["verification"] = verification
        return item

    def verify_late_evidence_addendum(
        self,
        addendum_id: str,
    ) -> dict[str, Any]:
        addendum_id = str(addendum_id or "").strip()
        with self.store.connect() as c:
            row = c.execute(
                """
                SELECT * FROM relational_late_evidence_addenda
                WHERE addendum_id=?
                """,
                (addendum_id,),
            ).fetchone()
            if row is None:
                return {
                    "ok": False,
                    "schema": LATE_EVIDENCE_ADDENDUM_SCHEMA,
                    "errors": ["missing_addendum"],
                }
            item = self._late_addendum_item(row)
            freeze = c.execute(
                """
                SELECT * FROM relational_formal_eod_freezes
                WHERE freeze_id=?
                """,
                (item["formal_freeze_id"],),
            ).fetchone()
            placeholders = ",".join(
                "?" for _ in item["evidence_event_ids"]
            )
            events = (
                c.execute(
                    f"""
                    SELECT * FROM evidence_events
                    WHERE event_id IN ({placeholders})
                    """,
                    tuple(item["evidence_event_ids"]),
                ).fetchall()
                if placeholders
                else []
            )
            prior = (
                c.execute(
                    """
                    SELECT * FROM relational_late_evidence_addenda
                    WHERE addendum_id=?
                    """,
                    (item["prior_addendum_id"],),
                ).fetchone()
                if item["prior_addendum_id"]
                else None
            )

        errors: list[str] = []
        core = self._late_addendum_core(
            addendum_id=item["addendum_id"],
            relation_id=item["relation_id"],
            close_date=item["close_date"],
            version=int(item["version"]),
            prior_addendum_id=item["prior_addendum_id"],
            formal_freeze_id=item["formal_freeze_id"],
            formal_freeze_sha256=item["formal_freeze_sha256"],
            formal_close_id=item["formal_close_id"],
            frozen_source_horizon_sequence=int(
                item["frozen_source_horizon_sequence"]
            ),
            new_evidence_event_id=item[
                "new_evidence_event_id"
            ],
            evidence_event_ids=item["evidence_event_ids"],
            latest_ingest_sequence=int(
                item["latest_ingest_sequence"]
            ),
        )
        expected_hash = hashlib.sha256(
            _json(core).encode("utf-8")
        ).hexdigest()
        if item["addendum_sha256"] != expected_hash:
            errors.append("addendum_hash_mismatch")
        if item["status"] != "HISTORICAL_ADDENDUM":
            errors.append("invalid_addendum_status")
        if freeze is None:
            errors.append("formal_freeze_missing")
        else:
            freeze_metadata = _decode(
                freeze["metadata_json"], {}
            )
            if (
                str(freeze["relation_id"]) != item["relation_id"]
                or str(freeze["close_date"]) != item["close_date"]
                or str(freeze["close_id"])
                != item["formal_close_id"]
                or str(freeze["freeze_sha256"])
                != item["formal_freeze_sha256"]
                or int(freeze["source_horizon_sequence"])
                != int(item["frozen_source_horizon_sequence"])
                or str(freeze["status"]) != "FROZEN"
                or freeze_metadata.get(
                    "formal_close_is_immutable"
                )
                is not True
                or freeze_metadata.get(
                    "later_recovered_same_day_evidence"
                )
                != "historical_addendum_only"
            ):
                errors.append("formal_freeze_lineage_mismatch")

        event_map = {
            str(event["event_id"]): event
            for event in events
        }
        if len(event_map) != len(item["evidence_event_ids"]):
            errors.append("addendum_evidence_missing")
        sequences: list[int] = []
        for event_id in item["evidence_event_ids"]:
            event = event_map.get(str(event_id))
            if event is None:
                continue
            sequence = int(event["ingest_sequence"])
            sequences.append(sequence)
            if (
                str(event["relation_id"]) != item["relation_id"]
                or str(event["event_time"])[:10]
                != item["close_date"]
                or sequence
                <= int(item["frozen_source_horizon_sequence"])
            ):
                errors.append(
                    "late_evidence_lineage_mismatch"
                )
                break
        if (
            not item["evidence_event_ids"]
            or item["evidence_event_ids"][-1]
            != item["new_evidence_event_id"]
        ):
            errors.append("version_delta_mismatch")
        expected_latest = (
            max(sequences)
            if sequences
            else int(item["frozen_source_horizon_sequence"])
        )
        if int(item["latest_ingest_sequence"]) != expected_latest:
            errors.append("latest_ingest_sequence_mismatch")

        if int(item["version"]) == 1:
            if prior is not None or item["prior_addendum_id"] is not None:
                errors.append("invalid_initial_version_lineage")
            if len(item["evidence_event_ids"]) != 1:
                errors.append("invalid_initial_evidence_set")
        else:
            if prior is None:
                errors.append("prior_addendum_missing")
            else:
                prior_item = self._late_addendum_item(prior)
                if (
                    int(prior_item["version"])
                    != int(item["version"]) - 1
                    or prior_item["relation_id"] != item["relation_id"]
                    or prior_item["close_date"] != item["close_date"]
                    or prior_item["evidence_event_ids"]
                    != item["evidence_event_ids"][:-1]
                ):
                    errors.append("version_lineage_mismatch")

        metadata = item.get("metadata") or {}
        if (
            metadata.get("formal_history_rewritten") is not False
            or metadata.get("frozen_source_horizon_rewritten")
            is not False
            or metadata.get("source_evidence_mutated") is not False
            or metadata.get("runtime_eligibility_changed") is not False
            or metadata.get("reanalysis_performed") is not False
            or metadata.get("historical_reconstruction_performed")
            is not False
        ):
            errors.append("authority_boundary_mismatch")

        return {
            "ok": not errors,
            "schema": LATE_EVIDENCE_ADDENDUM_SCHEMA,
            "owner": "LateEvidenceHandler",
            "addendum_id": item["addendum_id"],
            "relation_id": item["relation_id"],
            "close_date": item["close_date"],
            "version": int(item["version"]),
            "active": bool(item["active"]),
            "formal_freeze_id": item["formal_freeze_id"],
            "formal_close_id": item["formal_close_id"],
            "frozen_source_horizon_sequence":
                int(item["frozen_source_horizon_sequence"]),
            "latest_ingest_sequence":
                int(item["latest_ingest_sequence"]),
            "evidence_event_count":
                len(item["evidence_event_ids"]),
            "errors": errors,
            "authority": {
                "formal_history_rewritten": False,
                "source_evidence_mutated": False,
                "runtime_eligibility_changed": False,
                "reanalysis_performed": False,
                "historical_reconstruction_performed": False,
            },
        }

    def query_patterns(
        self,
        relation_id: str,
        *,
        context_regime: str | None = None,
        domain: str | None = None,
        limit: int = 200,
        runtime_eligible_only: bool = False,
    ) -> dict[str, Any]:
        self.store.get_relation(relation_id)
        events, actions, annotation_rows = self._episode_rows(
            relation_id,
            runtime_eligible_only=runtime_eligible_only,
        )
        annotations = {
            row["episode_id"]: self._annotation(row)
            for row in annotation_rows
        }
        actions_by_event: dict[str, list[dict[str, Any]]] = defaultdict(list)
        for row in actions:
            item = dict(row)
            item["metadata"] = _decode(item.pop("metadata_json"), {})
            actions_by_event[str(row["event_id"])].append(item)

        episodes: dict[str, dict[str, Any]] = {}
        for row in events:
            episode_id = str(row["episode_id"] or row["event_id"])
            item = episodes.setdefault(
                episode_id,
                {
                    "episode_id": episode_id,
                    "events": [],
                    "source_anchors": set(),
                    "channels": set(),
                    "modalities": set(),
                    "domains": set(),
                    "source_context_regimes": set(),
                    "annotation": annotations.get(episode_id),
                },
            )
            item["events"].append(row)
            item["source_anchors"].add(
                (
                    str(row["source_kind"]),
                    str(row["source_ref"]),
                    str(row["source_revision_id"]),
                    str(row["evidence_unit_id"]),
                )
            )
            if row["channel"]:
                item["channels"].add(str(row["channel"]))
            item["modalities"].add(str(row["modality"]))
            event_metadata = _decode(row["metadata_json"], {})
            if isinstance(event_metadata, dict):
                source_regime = str(
                    event_metadata.get("context_regime") or ""
                ).strip().lower()
                if source_regime:
                    item["source_context_regimes"].add(source_regime)
            for action in actions_by_event.get(str(row["event_id"]), []):
                item["domains"].add(str(action.get("domain") or "").lower())

        selected = []
        for episode in episodes.values():
            annotation = episode["annotation"]
            source_regimes = sorted(
                episode["source_context_regimes"]
            )
            episode_regime = str(
                (annotation or {}).get("context_regime")
                or (source_regimes[0] if len(source_regimes) == 1 else "")
                or "unknown"
            ).lower()
            explicit_domains = set((annotation or {}).get("domains") or [])
            effective_domains = set(episode["domains"]) | explicit_domains
            if context_regime and episode_regime != str(context_regime).lower():
                continue
            if domain and str(domain).lower() not in effective_domains:
                continue
            selected.append(
                {
                    "episode_id": episode["episode_id"],
                    "event_count": len(episode["events"]),
                    "source_anchor_count": len(episode["source_anchors"]),
                    "source_anchors": [
                        {
                            "source_kind": anchor[0],
                            "source_ref": anchor[1],
                            "source_revision_id": anchor[2],
                            "evidence_unit_id": anchor[3],
                        }
                        for anchor in sorted(episode["source_anchors"])
                    ],
                    "channels": sorted(episode["channels"]),
                    "modalities": sorted(episode["modalities"]),
                    "domains": sorted(effective_domains),
                    "context_regime": episode_regime,
                    "source_context_regimes": source_regimes,
                    "control_role": str(
                        (annotation or {}).get("control_role") or "unknown"
                    ),
                    "independence_key": str(
                        (annotation or {}).get("independence_key")
                        or episode["episode_id"]
                    ),
                    "sampling_frame": (annotation or {}).get("sampling_frame"),
                    "coverage": self._coverage_summary(episode["events"]),
                    "first_event_time": str(episode["events"][0]["event_time"]),
                    "last_event_time": str(episode["events"][-1]["event_time"]),
                }
            )

        selected.sort(key=lambda item: item["last_event_time"], reverse=True)
        selected = selected[: max(1, min(1000, int(limit)))]

        independence_groups: dict[str, list[str]] = defaultdict(list)
        channel_counts: Counter[str] = Counter()
        modality_counts: Counter[str] = Counter()
        for item in selected:
            independence_groups[item["independence_key"]].append(item["episode_id"])
            for channel in item["channels"]:
                channel_counts[channel] += 1
            for modality in item["modalities"]:
                modality_counts[modality] += 1

        total_episodes = len(selected)
        top_channel_share = (
            max(channel_counts.values()) / total_episodes
            if total_episodes and channel_counts
            else 0.0
        )
        top_modality_share = (
            max(modality_counts.values()) / total_episodes
            if total_episodes and modality_counts
            else 0.0
        )
        controls = [
            item for item in selected
            if item["control_role"] in {"negative_control", "neutral_control"}
        ]
        contradictions = [
            item for item in selected
            if item["control_role"] == "contradictory"
        ]

        return {
            "ok": True,
            "schema": "MSC-RELATIONAL-HISTORIAN-1.0",
            "relation_id": relation_id,
            "query": {
                "context_regime": context_regime,
                "domain": domain,
                "runtime_eligible_only": bool(runtime_eligible_only),
            },
            "episodes": selected,
            "summary": {
                "episode_count": total_episodes,
                "independent_anchor_count": len(independence_groups),
                "negative_or_neutral_control_count": len(controls),
                "contradictory_example_count": len(contradictions),
            },
            "independence": {
                "groups": {
                    key: sorted(value)
                    for key, value in sorted(independence_groups.items())
                },
                "one_group_maximum_evidentiary_unit": True,
                "multiple_turns_in_burst_are_not_longitudinal_anchors": True,
                "shared_ancestry_does_not_multiply_weight": True,
            },
            "controls": controls,
            "contradictions": contradictions,
            "sampling_bias": {
                "channel_episode_counts": dict(channel_counts),
                "modality_episode_counts": dict(modality_counts),
                "top_channel_share": top_channel_share,
                "top_modality_share": top_modality_share,
                "channel_concentration_warning": top_channel_share >= 0.80,
                "modality_concentration_warning": top_modality_share >= 0.80,
                "absence_is_not_inactivity": True,
            },
            "authority": {
                "creates_evidence": False,
                "hidden_state_oracle": False,
                "same_event_post_state_allowed": False,
                "historical_prior_is_current_fact": False,
                "runtime_eligible_filter_applied": bool(
                    runtime_eligible_only
                ),
            },
        }
