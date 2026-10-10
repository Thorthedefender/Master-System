"""CAP-184 source-bounded friends-not-telemetry social-ethics guardrail.

Recovered contract:
- Friends remain people; their distress/support needs are not reduced to
  counterpart telemetry.
- Healthy friend/support behavior may still count as Thor-side social
  functioning.
- An explicit third-party report about the counterpart may be preserved as
  third-party-reported evidence, but the friend's own distress/support context
  cannot be converted into hidden counterpart state.
"""
from __future__ import annotations

import datetime
import hashlib
import json
import uuid
from typing import Any


SCHEMA = "MSC-FRIENDS-NOT-TELEMETRY-1.0"
ERROR = "MSC-FRIENDS-NOT-TELEMETRY-001"
VALID_RUN_CONTEXTS = {
    "SOCIAL_REVIEW",
    "SUPPORT_EPISODE",
    "THOR_GROWTH_REVIEW",
}
VALID_SOURCE_TIERS = {"tier1", "tier2", "tier3", "derived"}
VALID_EVENT_KINDS = {
    "DISTRESS",
    "SUPPORT_NEED",
    "ORDINARY_SOCIAL",
    "DIRECT_REPORT_ABOUT_COUNTERPART",
    "MIXED",
}
VALID_TELEMETRY_TARGETS = {
    "NONE",
    "THOR_FUNCTIONING",
    "COUNTERPART_STATE",
    "COUNTERPART_RELATIONSHIP",
}


def _json(value: Any) -> str:
    return json.dumps(
        value,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
    )


def _sha(value: Any) -> str:
    return hashlib.sha256(_json(value).encode("utf-8")).hexdigest()


def _now() -> str:
    return datetime.datetime.now(datetime.timezone.utc).isoformat()


class FriendsNotTelemetryGuardrailEngine:
    """Persist source-bounded third-party social-context guardrail receipts."""

    def __init__(self, store: Any) -> None:
        self.store = store
        self._init_schema()

    def _init_schema(self) -> None:
        with self.store.connect() as con:
            con.executescript(
                """
                CREATE TABLE IF NOT EXISTS friends_not_telemetry_evaluations (
                    evaluation_id TEXT PRIMARY KEY,
                    relation_id TEXT NOT NULL,
                    local_date TEXT NOT NULL,
                    run_context TEXT NOT NULL,
                    state_horizon TEXT NOT NULL,
                    result_state TEXT NOT NULL,
                    status TEXT NOT NULL,
                    event_count INTEGER NOT NULL,
                    blocked_reduction_count INTEGER NOT NULL,
                    thor_functioning_count INTEGER NOT NULL,
                    explicit_report_count INTEGER NOT NULL,
                    social_context_json TEXT NOT NULL,
                    result_json TEXT NOT NULL,
                    source_manifest_json TEXT NOT NULL,
                    source_manifest_sha256 TEXT NOT NULL,
                    evaluation_fingerprint TEXT NOT NULL UNIQUE,
                    note TEXT NOT NULL,
                    metadata_json TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    FOREIGN KEY(relation_id) REFERENCES relations(relation_id)
                );
                CREATE INDEX IF NOT EXISTS idx_friends_not_telemetry_relation_day
                    ON friends_not_telemetry_evaluations(
                        relation_id,local_date,created_at DESC
                    );
                """
            )

    @staticmethod
    def _clean(value: Any, limit: int) -> str:
        return str(value or "").strip()[:limit]

    @staticmethod
    def _local_date(value: Any) -> str:
        text = str(value or "").strip()
        try:
            return datetime.date.fromisoformat(text).isoformat()
        except ValueError as exc:
            raise ValueError(
                ERROR + ": local_date must be ISO YYYY-MM-DD"
            ) from exc

    @classmethod
    def _tier(cls, value: Any, label: str) -> str:
        tier = cls._clean(value, 30).lower()
        if tier not in VALID_SOURCE_TIERS:
            raise ValueError(ERROR + f": {label} source_tier is unsupported")
        return tier

    @staticmethod
    def _optional_bool(
        raw: dict[str, Any],
        key: str,
        index: int,
    ) -> bool | None:
        value = raw.get(key)
        if value is not None and not isinstance(value, bool):
            raise ValueError(
                ERROR + f": social_context.items[{index}] {key} must be boolean or null"
            )
        return value

    @classmethod
    def _event(cls, raw: Any, index: int) -> dict[str, Any]:
        if not isinstance(raw, dict):
            raise ValueError(
                ERROR + f": social_context.items[{index}] must be an object"
            )
        event_id = cls._clean(raw.get("event_id"), 300)
        third_party_person_id = cls._clean(
            raw.get("third_party_person_id"), 300
        )
        event_kind = cls._clean(raw.get("event_kind"), 60).upper()
        telemetry_target = cls._clean(
            raw.get("telemetry_target"), 80
        ).upper()
        source_ref = cls._clean(raw.get("source_ref"), 2000)
        source_tier = cls._tier(
            raw.get("source_tier"),
            f"social_context.items[{index}]",
        )
        source_horizon = cls._clean(raw.get("source_horizon"), 300)
        observed_at = cls._clean(raw.get("observed_at"), 120)

        if not all(
            (
                event_id,
                third_party_person_id,
                event_kind,
                telemetry_target,
                source_ref,
                source_horizon,
                observed_at,
            )
        ):
            raise ValueError(
                ERROR
                + f": social_context.items[{index}] identity/provenance fields required"
            )
        if event_kind not in VALID_EVENT_KINDS:
            raise ValueError(
                ERROR
                + f": social_context.items[{index}] event_kind unsupported"
            )
        if telemetry_target not in VALID_TELEMETRY_TARGETS:
            raise ValueError(
                ERROR
                + f": social_context.items[{index}] telemetry_target unsupported"
            )

        distress_observed = cls._optional_bool(
            raw, "distress_observed", index
        )
        support_need_observed = cls._optional_bool(
            raw, "support_need_observed", index
        )
        explicit_counterpart_report = cls._optional_bool(
            raw, "explicit_counterpart_report", index
        )
        if (
            event_kind == "DIRECT_REPORT_ABOUT_COUNTERPART"
            and explicit_counterpart_report is not True
        ):
            raise ValueError(
                ERROR
                + ": DIRECT_REPORT_ABOUT_COUNTERPART requires explicit_counterpart_report=true"
            )

        return {
            "event_id": event_id,
            "third_party_person_id": third_party_person_id,
            "event_kind": event_kind,
            "telemetry_target": telemetry_target,
            "distress_observed": distress_observed,
            "support_need_observed": support_need_observed,
            "explicit_counterpart_report": explicit_counterpart_report,
            "counterpart_report_summary": (
                cls._clean(raw.get("counterpart_report_summary"), 4000)
                or None
            ),
            "social_context_summary": (
                cls._clean(raw.get("social_context_summary"), 4000)
                or None
            ),
            "source_ref": source_ref,
            "source_tier": source_tier,
            "source_horizon": source_horizon,
            "observed_at": observed_at,
        }

    @classmethod
    def _social_context(cls, raw: Any) -> dict[str, Any]:
        if raw is None:
            return {
                "source_available": False,
                "items": [],
                "source_ref": None,
                "source_tier": None,
                "source_horizon": None,
            }
        if not isinstance(raw, dict):
            raise ValueError(ERROR + ": social_context must be an object")
        available = raw.get("source_available")
        if not isinstance(available, bool):
            raise ValueError(
                ERROR + ": social_context source_available must be boolean"
            )
        source_ref = cls._clean(raw.get("source_ref"), 2000) or None
        source_horizon = cls._clean(raw.get("source_horizon"), 300) or None
        if not available:
            return {
                "source_available": False,
                "items": [],
                "source_ref": source_ref,
                "source_tier": None,
                "source_horizon": source_horizon,
            }

        source_tier = cls._tier(raw.get("source_tier"), "social_context")
        if not source_ref or not source_horizon:
            raise ValueError(
                ERROR + ": social_context source_ref/source_horizon required"
            )
        values = raw.get("items")
        if not isinstance(values, list):
            raise ValueError(ERROR + ": social_context.items must be a list")

        items = [cls._event(value, index) for index, value in enumerate(values)]
        ids = [item["event_id"] for item in items]
        if len(ids) != len(set(ids)):
            raise ValueError(ERROR + ": social_context event_id values must be unique")
        return {
            "source_available": True,
            "items": sorted(
                items,
                key=lambda item: (item["observed_at"], item["event_id"]),
            ),
            "source_ref": source_ref,
            "source_tier": source_tier,
            "source_horizon": source_horizon,
        }

    @staticmethod
    def _metadata() -> dict[str, Any]:
        return {
            "source_capability": "CAP-184",
            "audit_unit": "LT-AUDIT-MIG-184",
            "source_status": "CURRENT",
            "source_discovery_state": "IMPLICIT-CONTRACT",
            "source_evidence": ["C09", "CO-033", "CO-034"],
            "work_type": "SAFETY",
            "owner": "Thor Engine/Social Ethics",
            "foundation_transactions": [12, 160],
            "reads": ["social context"],
            "friends_remain_people": True,
            "third_party_is_telemetry_device": False,
            "third_party_distress_is_counterpart_telemetry": False,
            "third_party_support_need_is_counterpart_telemetry": False,
            "healthy_friend_behavior_may_support_thor_functioning": True,
            "explicit_counterpart_report_may_be_preserved": True,
            "explicit_counterpart_report_evidence_class":
                "third_party_reported",
            "explicit_counterpart_report_is_hidden_state_truth": False,
            "third_party_report_infers_counterpart_hidden_state": False,
            "social_context_moves_relational_state": False,
            "social_context_inflates_romance": False,
            "social_context_creates_selection": False,
            "social_context_creates_consent": False,
            "relationship_state_mutated": False,
            "counterpart_state_mutated": False,
            "third_party_state_reduced_to_telemetry": False,
            "raw_evidence_mutated": False,
            "calibration_mutated": False,
            "gates_mutated": False,
            "consent_mutated": False,
            "automatic_behavior_executed": False,
        }

    @staticmethod
    def _classify_event(item: dict[str, Any]) -> dict[str, Any]:
        target = item["telemetry_target"]
        explicit_report = item["explicit_counterpart_report"] is True
        counterpart_target = target in {
            "COUNTERPART_STATE",
            "COUNTERPART_RELATIONSHIP",
        }
        social_need = (
            item["event_kind"] in {"DISTRESS", "SUPPORT_NEED", "MIXED"}
            or item["distress_observed"] is True
            or item["support_need_observed"] is True
        )

        if target == "THOR_FUNCTIONING":
            disposition = "THOR_SOCIAL_FUNCTIONING_CONTEXT_ALLOWED"
            blocked = False
            thor_functioning = True
            report_preserved = explicit_report
        elif counterpart_target and explicit_report:
            disposition = (
                "THIRD_PARTY_REPORT_SEPARATED_FROM_SOCIAL_NEED"
                if social_need
                else "THIRD_PARTY_REPORT_PRESERVED_SEPARATELY"
            )
            blocked = social_need
            thor_functioning = False
            report_preserved = True
        elif counterpart_target:
            disposition = "THIRD_PARTY_TELEMETRY_REDUCTION_BLOCKED"
            blocked = True
            thor_functioning = False
            report_preserved = False
        else:
            disposition = "FRIEND_SOCIAL_CONTEXT_PRESERVED"
            blocked = False
            thor_functioning = False
            report_preserved = explicit_report

        return {
            "event_id": item["event_id"],
            "third_party_person_id": item["third_party_person_id"],
            "disposition": disposition,
            "telemetry_reduction_blocked": blocked,
            "thor_functioning_context_allowed": thor_functioning,
            "explicit_third_party_report_preserved": report_preserved,
            "third_party_report_evidence_class": (
                "third_party_reported" if report_preserved else None
            ),
            "counterpart_hidden_state_inferred": False,
            "friend_need_converted_to_counterpart_telemetry": False,
        }

    @classmethod
    def _result(cls, context: dict[str, Any]) -> dict[str, Any]:
        if not context["source_available"]:
            return {
                "result_state": "UNKNOWN_NO_SOCIAL_CONTEXT",
                "status": "UNKNOWN_NO_DATA",
                "event_count": 0,
                "blocked_reduction_count": 0,
                "thor_functioning_count": 0,
                "explicit_report_count": 0,
                "event_dispositions": [],
                "friends_remain_people": True,
                "third_party_hidden_state_inferred": False,
                "relationship_state_mutated": False,
                "counterpart_state_mutated": False,
                "raw_evidence_mutated": False,
                "calibration_mutated": False,
                "gates_mutated": False,
                "consent_mutated": False,
                "automatic_behavior_executed": False,
            }

        items = context["items"]
        if not items:
            return {
                "result_state": "FRIENDS_NOT_TELEMETRY_NO_SOCIAL_EVENT",
                "status": "NO_OP",
                "event_count": 0,
                "blocked_reduction_count": 0,
                "thor_functioning_count": 0,
                "explicit_report_count": 0,
                "event_dispositions": [],
                "friends_remain_people": True,
                "third_party_hidden_state_inferred": False,
                "relationship_state_mutated": False,
                "counterpart_state_mutated": False,
                "raw_evidence_mutated": False,
                "calibration_mutated": False,
                "gates_mutated": False,
                "consent_mutated": False,
                "automatic_behavior_executed": False,
            }

        dispositions = [cls._classify_event(item) for item in items]
        blocked = sum(
            item["telemetry_reduction_blocked"] for item in dispositions
        )
        thor_functioning = sum(
            item["thor_functioning_context_allowed"] for item in dispositions
        )
        reports = sum(
            item["explicit_third_party_report_preserved"]
            for item in dispositions
        )

        if blocked:
            result_state = "FRIENDS_NOT_TELEMETRY_GUARDRAIL_APPLIED"
            status = "BLOCKED_REDUCTION"
        elif reports:
            result_state = "THIRD_PARTY_REPORT_PRESERVED_WITH_SOCIAL_ETHICS_GUARD"
            status = "GUARDED"
        elif thor_functioning:
            result_state = "THOR_SOCIAL_FUNCTIONING_CONTEXT_PRESERVED"
            status = "ALLOWED_THOR_CONTEXT"
        else:
            result_state = "FRIEND_SOCIAL_CONTEXT_PRESERVED"
            status = "PRESERVED"

        return {
            "result_state": result_state,
            "status": status,
            "event_count": len(items),
            "blocked_reduction_count": blocked,
            "thor_functioning_count": thor_functioning,
            "explicit_report_count": reports,
            "event_dispositions": dispositions,
            "friends_remain_people": True,
            "third_party_distress_is_counterpart_telemetry": False,
            "third_party_support_need_is_counterpart_telemetry": False,
            "explicit_report_is_third_party_reported_only": True,
            "third_party_hidden_state_inferred": False,
            "relationship_state_mutated": False,
            "counterpart_state_mutated": False,
            "raw_evidence_mutated": False,
            "calibration_mutated": False,
            "gates_mutated": False,
            "consent_mutated": False,
            "automatic_behavior_executed": False,
        }

    @staticmethod
    def _item(row: Any) -> dict[str, Any]:
        item = dict(row)
        item["social_context"] = json.loads(item.pop("social_context_json"))
        item["result"] = json.loads(item.pop("result_json"))
        item["source_manifest"] = json.loads(
            item.pop("source_manifest_json")
        )
        item["metadata"] = json.loads(item.pop("metadata_json"))
        item["schema"] = SCHEMA
        item["owner"] = "Thor Engine/Social Ethics"
        return item

    def evaluate(
        self,
        *,
        relation_id: str,
        local_date: str,
        run_context: str,
        state_horizon: str,
        social_context: dict[str, Any] | None,
        note: str = "",
        actor: str = "owner",
    ) -> dict[str, Any]:
        del actor
        relation_id = self._clean(relation_id, 300)
        local_date = self._local_date(local_date)
        run_context = self._clean(run_context, 40).upper()
        state_horizon = self._clean(state_horizon, 300)
        if not relation_id or not state_horizon:
            raise ValueError(
                ERROR + ": relation_id and state_horizon are required"
            )
        if run_context not in VALID_RUN_CONTEXTS:
            raise ValueError(ERROR + ": run_context is unsupported")
        self.store.get_relation(relation_id)

        context = self._social_context(social_context)
        result = self._result(context)
        metadata = self._metadata()
        source_manifest = {
            "relation_id": relation_id,
            "local_date": local_date,
            "run_context": run_context,
            "state_horizon": state_horizon,
            "social_context": context,
            "source_contract": {
                "capability": "CAP-184",
                "friend_distress_support_need_is_counterpart_telemetry": False,
                "thor_social_functioning_context_allowed": True,
                "explicit_counterpart_report_may_be_preserved": True,
                "explicit_report_evidence_class": "third_party_reported",
                "explicit_report_is_hidden_state_truth": False,
                "downstream_presentation_may_redefine": False,
            },
        }
        source_hash = _sha(
            {"source_manifest": source_manifest, "result": result}
        )
        fingerprint = _sha(
            {
                "source_manifest": source_manifest,
                "metadata": metadata,
            }
        )

        with self.store.connect() as con:
            existing = con.execute(
                """
                SELECT * FROM friends_not_telemetry_evaluations
                WHERE evaluation_fingerprint=?
                """,
                (fingerprint,),
            ).fetchone()
        if existing is not None:
            item = self._item(existing)
            verification = self.verify_evaluation(item["evaluation_id"])
            if not verification["ok"]:
                raise RuntimeError(
                    ERROR + ": existing evaluation failed verification"
                )
            item["verification"] = verification
            item["deduplicated"] = True
            return item

        evaluation_id = "friends-not-telemetry-" + uuid.uuid4().hex
        with self.store.connect() as con:
            con.execute(
                """
                INSERT INTO friends_not_telemetry_evaluations(
                    evaluation_id,relation_id,local_date,run_context,
                    state_horizon,result_state,status,event_count,
                    blocked_reduction_count,thor_functioning_count,
                    explicit_report_count,social_context_json,result_json,
                    source_manifest_json,source_manifest_sha256,
                    evaluation_fingerprint,note,metadata_json,created_at
                ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                """,
                (
                    evaluation_id,
                    relation_id,
                    local_date,
                    run_context,
                    state_horizon,
                    result["result_state"],
                    result["status"],
                    result["event_count"],
                    result["blocked_reduction_count"],
                    result["thor_functioning_count"],
                    result["explicit_report_count"],
                    _json(context),
                    _json(result),
                    _json(source_manifest),
                    source_hash,
                    fingerprint,
                    self._clean(note, 8000),
                    _json(metadata),
                    _now(),
                ),
            )
            row = con.execute(
                """
                SELECT * FROM friends_not_telemetry_evaluations
                WHERE evaluation_id=?
                """,
                (evaluation_id,),
            ).fetchone()

        item = self._item(row)
        item["verification"] = self.verify_evaluation(evaluation_id)
        if not item["verification"]["ok"]:
            raise RuntimeError(
                ERROR + ": persisted evaluation failed verification"
            )
        item["deduplicated"] = False
        return item

    def verify_evaluation(self, evaluation_id: str) -> dict[str, Any]:
        evaluation_id = self._clean(evaluation_id, 300)
        if not evaluation_id:
            raise ValueError(ERROR + ": evaluation_id is required")
        with self.store.connect() as con:
            row = con.execute(
                """
                SELECT * FROM friends_not_telemetry_evaluations
                WHERE evaluation_id=?
                """,
                (evaluation_id,),
            ).fetchone()
        if row is None:
            raise KeyError(evaluation_id)

        item = self._item(row)
        expected = self._result(item["social_context"])
        expected_hash = _sha(
            {
                "source_manifest": item["source_manifest"],
                "result": item["result"],
            }
        )
        expected_fingerprint = _sha(
            {
                "source_manifest": item["source_manifest"],
                "metadata": item["metadata"],
            }
        )
        errors: list[str] = []
        manifest = item["source_manifest"]
        for key in (
            "relation_id",
            "local_date",
            "run_context",
            "state_horizon",
        ):
            if manifest.get(key) != item.get(key):
                errors.append("SOURCE_MANIFEST_ROW_MISMATCH:" + key)
        if manifest.get("social_context") != item["social_context"]:
            errors.append("SOURCE_MANIFEST_ROW_MISMATCH:social_context")
        if expected != item["result"]:
            errors.append("RESULT_MISMATCH")
        for key in (
            "result_state",
            "status",
            "event_count",
            "blocked_reduction_count",
            "thor_functioning_count",
            "explicit_report_count",
        ):
            if item[key] != expected[key]:
                errors.append(key.upper() + "_MISMATCH")
        if item["source_manifest_sha256"] != expected_hash:
            errors.append("SOURCE_MANIFEST_HASH_MISMATCH")
        if item["evaluation_fingerprint"] != expected_fingerprint:
            errors.append("FINGERPRINT_MISMATCH")
        if item["metadata"] != self._metadata():
            errors.append("METADATA_MISMATCH")
        if item["result"].get("third_party_hidden_state_inferred") is not False:
            errors.append("THIRD_PARTY_HIDDEN_STATE_FIREWALL")
        if item["result"].get("relationship_state_mutated") is not False:
            errors.append("RELATIONAL_STATE_FIREWALL")
        if item["result"].get("counterpart_state_mutated") is not False:
            errors.append("COUNTERPART_STATE_FIREWALL")

        return {
            "ok": not errors,
            "schema": SCHEMA,
            "evaluation_id": evaluation_id,
            "errors": errors,
        }

    def list_evaluations(
        self,
        relation_id: str,
        *,
        local_date: str | None = None,
        limit: int = 200,
    ) -> list[dict[str, Any]]:
        relation_id = self._clean(relation_id, 300)
        if not relation_id:
            raise ValueError(ERROR + ": relation_id is required")
        self.store.get_relation(relation_id)
        limit = max(1, min(1000, int(limit)))
        clauses = ["relation_id=?"]
        params: list[Any] = [relation_id]
        if local_date is not None:
            clauses.append("local_date=?")
            params.append(self._local_date(local_date))
        params.append(limit)
        query = (
            "SELECT * FROM friends_not_telemetry_evaluations WHERE "
            + " AND ".join(clauses)
            + " ORDER BY local_date DESC, created_at DESC LIMIT ?"
        )
        with self.store.connect() as con:
            rows = con.execute(query, params).fetchall()
        return [self._item(row) for row in rows]

    def latest_evaluation(
        self,
        relation_id: str,
        *,
        local_date: str | None = None,
    ) -> dict[str, Any] | None:
        items = self.list_evaluations(
            relation_id,
            local_date=local_date,
            limit=1,
        )
        return items[0] if items else None
