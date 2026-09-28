"""Historian / Pattern Engine for MSC Relational Calibration.

The Historian queries persisted source-grounded episodes. It does not create
new evidence and it does not infer hidden state. Independence, controls,
contradictions, regime match, coverage, and sampling concentration are explicit.
"""
from __future__ import annotations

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
