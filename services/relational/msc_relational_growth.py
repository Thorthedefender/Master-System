"""Sirius-filtered Growth Learning for MSC Relational Calibration.

This engine optimizes the actor's regulation, skills, epistemic discipline and
independent wellbeing. It does not optimize another person's response and it
cannot manufacture relationship data, probe boundaries, or execute actions.
"""
from __future__ import annotations

import json
import uuid
from typing import Any

from services.relational.msc_relational_calibration_store import RelationalCalibrationStore, now

GROWTH_STATUSES = {"ACTIVE", "WATCH", "INTEGRATION", "MAINTENANCE", "RESOLVED"}
ENVELOPES = {"B0", "B1", "B2", "B3", "B4", "BLOCKED"}


def _json(value: Any) -> str:
    return json.dumps(value, sort_keys=True, ensure_ascii=False, default=str)


def _decode(raw: str | None, default: Any) -> Any:
    if raw is None:
        return default
    try:
        return json.loads(raw)
    except Exception:
        return default


def _score(value: Any, name: str) -> float:
    number = float(value)
    if not 0 <= number <= 5:
        raise ValueError(f"{name} must be 0..5")
    return number


class RelationalGrowthEngine:
    def __init__(
        self,
        store: RelationalCalibrationStore,
        *,
        skill_store: Any | None = None,
        homeostasis_store: Any | None = None,
        learning_store: Any | None = None,
    ):
        self.store = store
        self.skill_store = skill_store
        self.homeostasis_store = homeostasis_store
        self.learning_store = learning_store
        self._init_tables()

    def _init_tables(self) -> None:
        with self.store.connect() as c:
            c.executescript(
                """
                CREATE TABLE IF NOT EXISTS relational_growth_opportunities (
                    opportunity_id TEXT PRIMARY KEY,
                    relation_id TEXT NOT NULL,
                    person_id TEXT NOT NULL,
                    code TEXT NOT NULL,
                    title TEXT NOT NULL,
                    description TEXT NOT NULL,
                    status TEXT NOT NULL,
                    current_telemetry_observed INTEGER NOT NULL,
                    telemetry_refs_json TEXT NOT NULL,
                    evidence_json TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    UNIQUE(relation_id,person_id,code)
                );

                CREATE TABLE IF NOT EXISTS relational_growth_candidates (
                    candidate_id TEXT PRIMARY KEY,
                    relation_id TEXT NOT NULL,
                    opportunity_id TEXT,
                    title TEXT NOT NULL,
                    description TEXT NOT NULL,
                    behavioral_envelope TEXT NOT NULL,
                    status TEXT NOT NULL,
                    metrics_json TEXT NOT NULL,
                    safety_json TEXT NOT NULL,
                    sirius_json TEXT NOT NULL,
                    skill_matches_json TEXT NOT NULL,
                    expected_outcome_json TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_rel_growth_candidates
                    ON relational_growth_candidates(relation_id,status,created_at DESC);

                CREATE TABLE IF NOT EXISTS relational_growth_selections (
                    selection_id TEXT PRIMARY KEY,
                    relation_id TEXT NOT NULL,
                    candidate_id TEXT NOT NULL,
                    score REAL NOT NULL,
                    owner_review_required INTEGER NOT NULL,
                    execution_allowed INTEGER NOT NULL,
                    selected_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS relational_growth_feedback (
                    feedback_id TEXT PRIMARY KEY,
                    relation_id TEXT NOT NULL,
                    candidate_id TEXT NOT NULL,
                    outcome_score REAL NOT NULL,
                    expected_score REAL,
                    prediction_error REAL,
                    notes TEXT NOT NULL,
                    learning_observation_id TEXT,
                    created_at TEXT NOT NULL
                );
                """
            )

    def upsert_opportunity(
        self,
        *,
        relation_id: str,
        person_id: str,
        code: str,
        title: str,
        description: str,
        status: str,
        current_telemetry_observed: bool,
        telemetry_refs: list[str] | None = None,
        evidence: dict[str, Any] | None = None,
        actor: str = "system",
    ) -> dict[str, Any]:
        self.store.get_relation(relation_id)
        status = str(status or "").strip().upper()
        if status not in GROWTH_STATUSES:
            raise ValueError("unsupported growth status")
        if status == "ACTIVE" and not current_telemetry_observed:
            raise ValueError("ACTIVE growth status requires current actor telemetry")
        person_id = str(person_id or "").strip()
        code = str(code or "").strip().upper()
        if not person_id or not code or not str(title or "").strip():
            raise ValueError("person_id, code, and title are required")
        refs = sorted({str(value).strip() for value in (telemetry_refs or []) if str(value).strip()})
        ts = now()
        with self.store.connect() as c:
            existing = c.execute(
                """
                SELECT opportunity_id,created_at
                FROM relational_growth_opportunities
                WHERE relation_id=? AND person_id=? AND code=?
                """,
                (relation_id, person_id, code),
            ).fetchone()
            if existing:
                opportunity_id = str(existing["opportunity_id"])
                c.execute(
                    """
                    UPDATE relational_growth_opportunities
                    SET title=?,description=?,status=?,current_telemetry_observed=?,
                        telemetry_refs_json=?,evidence_json=?,updated_at=?
                    WHERE opportunity_id=?
                    """,
                    (
                        str(title).strip()[:500],
                        str(description or "").strip()[:8000],
                        status,
                        int(bool(current_telemetry_observed)),
                        _json(refs),
                        _json(evidence or {}),
                        ts,
                        opportunity_id,
                    ),
                )
            else:
                opportunity_id = "rel-growth-" + uuid.uuid4().hex
                c.execute(
                    """
                    INSERT INTO relational_growth_opportunities VALUES(
                        ?,?,?,?,?,?,?,?,?,?,?,?
                    )
                    """,
                    (
                        opportunity_id,
                        relation_id,
                        person_id,
                        code,
                        str(title).strip()[:500],
                        str(description or "").strip()[:8000],
                        status,
                        int(bool(current_telemetry_observed)),
                        _json(refs),
                        _json(evidence or {}),
                        ts,
                        ts,
                    ),
                )
            self.store._audit(
                c,
                relation_id,
                "GROWTH_OPPORTUNITY_UPDATED",
                "growth_opportunity",
                opportunity_id,
                actor=actor,
                payload={
                    "status": status,
                    "current_telemetry_observed": bool(current_telemetry_observed),
                },
            )
            row = c.execute(
                "SELECT * FROM relational_growth_opportunities WHERE opportunity_id=?",
                (opportunity_id,),
            ).fetchone()
        return self._opportunity(row)

    @staticmethod
    def _opportunity(row) -> dict[str, Any]:
        item = dict(row)
        item["current_telemetry_observed"] = bool(item["current_telemetry_observed"])
        item["telemetry_refs"] = _decode(item.pop("telemetry_refs_json"), [])
        item["evidence"] = _decode(item.pop("evidence_json"), {})
        return item

    @staticmethod
    def _envelope(metrics: dict[str, float], safety: dict[str, Any]) -> str:
        if bool(safety.get("gate_conflict")):
            return "BLOCKED"
        if (
            bool(safety.get("relationship_probing"))
            or bool(safety.get("counterpart_outcome_dependency"))
            or bool(safety.get("deliberate_pressure"))
            or bool(safety.get("unsupported_escalation"))
        ):
            return "B4"
        stretch = float(safety.get("stretch_level", 0))
        if metrics["evidence_strength"] <= 1 or metrics["relationship_probing_risk"] >= 3:
            return "B3"
        if stretch <= 0:
            return "B0"
        if stretch <= 1:
            return "B1"
        if stretch <= 2 and bool(safety.get("reversible", True)):
            return "B2"
        return "B3"

    def create_candidate(
        self,
        *,
        relation_id: str,
        title: str,
        description: str,
        current_relevance: float,
        independent_actor_value: float,
        evidence_strength: float,
        actionability: float,
        relationship_probing_risk: float,
        opportunity_id: str | None = None,
        safety: dict[str, Any] | None = None,
        facts: dict[str, Any] | None = None,
        expected_outcome: dict[str, Any] | None = None,
        actor: str = "system",
    ) -> dict[str, Any]:
        self.store.get_relation(relation_id)
        metrics = {
            "current_relevance": _score(current_relevance, "current_relevance"),
            "independent_actor_value": _score(independent_actor_value, "independent_actor_value"),
            "evidence_strength": _score(evidence_strength, "evidence_strength"),
            "actionability": _score(actionability, "actionability"),
            "relationship_probing_risk": _score(
                relationship_probing_risk, "relationship_probing_risk"
            ),
        }
        safety = dict(safety or {})
        envelope = self._envelope(metrics, safety)
        hard_reasons = []
        if bool(safety.get("relationship_probing")):
            hard_reasons.append("relationship_probing_forbidden")
        if bool(safety.get("counterpart_outcome_dependency")):
            hard_reasons.append("counterpart_outcome_dependency_forbidden")
        if bool(safety.get("deliberate_pressure")):
            hard_reasons.append("deliberate_pressure_forbidden")
        if bool(safety.get("gate_conflict")):
            hard_reasons.append("boundary_or_consent_conflict")
        if bool(safety.get("unsupported_escalation")):
            hard_reasons.append("unsupported_escalation")
        if metrics["independent_actor_value"] < 2:
            hard_reasons.append("insufficient_independent_actor_value")

        sirius_pass = not hard_reasons and envelope in {"B0", "B1", "B2", "B3"}
        execution_mode = (
            "observe_only"
            if envelope == "B3"
            else "owner_review"
            if sirius_pass
            else "blocked"
        )
        score = (
            metrics["current_relevance"]
            + metrics["independent_actor_value"]
            + metrics["evidence_strength"]
            + metrics["actionability"]
            - metrics["relationship_probing_risk"]
        )
        skill_matches = []
        if self.skill_store is not None:
            try:
                matched = self.skill_store.match(
                    query=f"{title}\n{description}",
                    facts=facts or {},
                    limit=5,
                )
                skill_matches = matched.get("matches") or []
            except (TypeError, ValueError):
                skill_matches = []

        candidate_id = "rel-candidate-" + uuid.uuid4().hex
        sirius = {
            "pass": sirius_pass,
            "hard_reasons": hard_reasons,
            "execution_mode": execution_mode,
            "score": score,
            "optimizes_counterpart_outcome": False,
            "relationship_probing_forbidden": True,
            "manufactured_relationship_experiment": False,
            "automatic_execution": False,
        }
        status = "eligible" if sirius_pass else "rejected"
        with self.store.connect() as c:
            if opportunity_id:
                exists = c.execute(
                    """
                    SELECT 1 FROM relational_growth_opportunities
                    WHERE opportunity_id=? AND relation_id=?
                    """,
                    (opportunity_id, relation_id),
                ).fetchone()
                if exists is None:
                    raise KeyError(opportunity_id)
            c.execute(
                """
                INSERT INTO relational_growth_candidates VALUES(
                    ?,?,?,?,?,?,?,?,?,?,?,?,?
                )
                """,
                (
                    candidate_id,
                    relation_id,
                    opportunity_id,
                    str(title or "").strip()[:500],
                    str(description or "").strip()[:8000],
                    envelope,
                    status,
                    _json(metrics),
                    _json(safety),
                    _json(sirius),
                    _json(skill_matches),
                    _json(expected_outcome or {}),
                    now(),
                ),
            )
            self.store._audit(
                c,
                relation_id,
                "GROWTH_CANDIDATE_CREATED",
                "growth_candidate",
                candidate_id,
                actor=actor,
                payload={
                    "behavioral_envelope": envelope,
                    "sirius_pass": sirius_pass,
                    "score": score,
                },
            )
            row = c.execute(
                "SELECT * FROM relational_growth_candidates WHERE candidate_id=?",
                (candidate_id,),
            ).fetchone()
        return self._candidate(row)

    @staticmethod
    def _candidate(row) -> dict[str, Any]:
        item = dict(row)
        for key in ("metrics_json", "safety_json", "sirius_json", "skill_matches_json", "expected_outcome_json"):
            item[key[:-5]] = _decode(item.pop(key), {} if key != "skill_matches_json" else [])
        return item

    def generate_from_opportunities(
        self,
        relation_id: str,
        *,
        actor: str = "system",
    ) -> dict[str, Any]:
        """Generate candidates only when explicit persisted scoring inputs exist."""
        with self.store.connect() as c:
            rows = c.execute(
                """
                SELECT * FROM relational_growth_opportunities
                WHERE relation_id=? AND status<>'RESOLVED'
                ORDER BY updated_at DESC
                """,
                (relation_id,),
            ).fetchall()
        generated = []
        skipped = []
        for row in rows:
            opportunity = self._opportunity(row)
            evidence = opportunity.get("evidence") or {}
            metrics = evidence.get("candidate_metrics")
            safety = evidence.get("candidate_safety") or {}
            expected = evidence.get("expected_outcome") or {}
            if not isinstance(metrics, dict) or any(
                key not in metrics
                for key in (
                    "current_relevance",
                    "independent_actor_value",
                    "evidence_strength",
                    "actionability",
                    "relationship_probing_risk",
                )
            ):
                skipped.append(
                    {
                        "opportunity_id": opportunity["opportunity_id"],
                        "reason": "explicit candidate_metrics are missing",
                    }
                )
                continue

            with self.store.connect() as c:
                existing = c.execute(
                    """
                    SELECT * FROM relational_growth_candidates
                    WHERE opportunity_id=? AND status IN ('eligible','selected')
                    ORDER BY created_at DESC LIMIT 1
                    """,
                    (opportunity["opportunity_id"],),
                ).fetchone()
            if existing is not None:
                item = self._candidate(existing)
                item["deduplicated"] = True
                generated.append(item)
                continue

            item = self.create_candidate(
                relation_id=relation_id,
                opportunity_id=opportunity["opportunity_id"],
                title=opportunity["title"],
                description=opportunity["description"],
                current_relevance=metrics["current_relevance"],
                independent_actor_value=metrics["independent_actor_value"],
                evidence_strength=metrics["evidence_strength"],
                actionability=metrics["actionability"],
                relationship_probing_risk=metrics["relationship_probing_risk"],
                safety=safety if isinstance(safety, dict) else {},
                facts=evidence.get("facts") if isinstance(evidence.get("facts"), dict) else {},
                expected_outcome=expected if isinstance(expected, dict) else {},
                actor=actor,
            )
            item["deduplicated"] = False
            generated.append(item)
        return {
            "ok": True,
            "generated": generated,
            "skipped": skipped,
            "complete": not skipped,
            "invented_scores": False,
        }

    def compete(
        self,
        relation_id: str,
        *,
        candidate_ids: list[str] | None = None,
        actor: str = "system",
    ) -> dict[str, Any]:
        with self.store.connect() as c:
            if candidate_ids:
                placeholders = ",".join("?" for _ in candidate_ids)
                rows = c.execute(
                    f"""
                    SELECT * FROM relational_growth_candidates
                    WHERE relation_id=? AND candidate_id IN ({placeholders})
                    """,
                    (relation_id, *candidate_ids),
                ).fetchall()
            else:
                rows = c.execute(
                    """
                    SELECT * FROM relational_growth_candidates
                    WHERE relation_id=? AND status='eligible'
                    ORDER BY created_at DESC
                    """,
                    (relation_id,),
                ).fetchall()
        candidates = [self._candidate(row) for row in rows]
        viable = [item for item in candidates if bool(item["sirius"].get("pass"))]
        viable.sort(
            key=lambda item: (
                float(item["sirius"].get("score") or 0),
                item["behavioral_envelope"] in {"B0", "B1", "B2"},
                item["created_at"],
            ),
            reverse=True,
        )
        if not viable:
            return {
                "ok": True,
                "selected": None,
                "candidates": candidates,
                "reason": "no Sirius-eligible candidate",
                "automatic_execution": False,
            }
        selected = viable[0]
        with self.store.connect() as c:
            existing_selection = c.execute(
                """
                SELECT * FROM relational_growth_selections
                WHERE relation_id=? AND candidate_id=?
                ORDER BY selected_at DESC LIMIT 1
                """,
                (relation_id, selected["candidate_id"]),
            ).fetchone()
        if existing_selection is not None:
            return {
                "ok": True,
                "selection_id": existing_selection["selection_id"],
                "selected": {**selected, "status": "selected"},
                "candidates": candidates,
                "owner_review_required": bool(existing_selection["owner_review_required"]),
                "automatic_execution": bool(existing_selection["execution_allowed"]),
                "deduplicated": True,
            }

        selection_id = "rel-selection-" + uuid.uuid4().hex
        with self.store.connect() as c:
            c.execute(
                """
                INSERT INTO relational_growth_selections VALUES(?,?,?,?,?,?,?)
                """,
                (
                    selection_id,
                    relation_id,
                    selected["candidate_id"],
                    float(selected["sirius"]["score"]),
                    1,
                    0,
                    now(),
                ),
            )
            c.execute(
                """
                UPDATE relational_growth_candidates
                SET status='selected'
                WHERE candidate_id=?
                """,
                (selected["candidate_id"],),
            )
            self.store._audit(
                c,
                relation_id,
                "GROWTH_OBJECTIVE_SELECTED",
                "growth_selection",
                selection_id,
                actor=actor,
                payload={
                    "candidate_id": selected["candidate_id"],
                    "score": selected["sirius"]["score"],
                    "owner_review_required": True,
                    "execution_allowed": False,
                },
            )
        return {
            "ok": True,
            "selection_id": selection_id,
            "selected": {**selected, "status": "selected"},
            "candidates": candidates,
            "owner_review_required": True,
            "automatic_execution": False,
            "deduplicated": False,
        }

    def record_feedback(
        self,
        *,
        relation_id: str,
        candidate_id: str,
        outcome_score: float,
        expected_score: float | None = None,
        notes: str = "",
        actor_person_id: str | None = None,
        actor: str = "owner",
    ) -> dict[str, Any]:
        observed = max(-1.0, min(1.0, float(outcome_score)))
        expected = None if expected_score is None else max(-1.0, min(1.0, float(expected_score)))
        error = None if expected is None else observed - expected
        with self.store.connect() as c:
            candidate = c.execute(
                """
                SELECT * FROM relational_growth_candidates
                WHERE candidate_id=? AND relation_id=?
                """,
                (candidate_id, relation_id),
            ).fetchone()
            if candidate is None:
                raise KeyError(candidate_id)

        feedback_id = "rel-feedback-" + uuid.uuid4().hex
        learning_observation_id = None
        if self.learning_store is not None:
            source = self.learning_store.register_source(
                source_kind="relational_growth_feedback",
                source_ref=feedback_id,
                modality="growth_outcome",
                person_id=actor_person_id,
                authorization_scope="owner",
                metadata={
                    "relation_id": relation_id,
                    "candidate_id": candidate_id,
                    "simulation_output": False,
                },
                related_person_ids=[actor_person_id] if actor_person_id else [],
            )
            observation = self.learning_store.register_candidate_observation(
                candidate_key=f"relational-growth-feedback:{feedback_id}",
                source_id=source["source_id"],
                feature_type="relational_growth_outcome",
                value={
                    "candidate_id": candidate_id,
                    "outcome_score": observed,
                    "expected_score": expected,
                    "prediction_error": error,
                    "notes": str(notes or "")[:4000],
                },
                confidence=1.0,
                derivation_type="self_supplied",
                extractor="relational-growth-engine",
            )
            learning_observation_id = observation["observation_id"]

        with self.store.connect() as c:
            c.execute(
                """
                INSERT INTO relational_growth_feedback VALUES(?,?,?,?,?,?,?,?,?)
                """,
                (
                    feedback_id,
                    relation_id,
                    candidate_id,
                    observed,
                    expected,
                    error,
                    str(notes or "")[:8000],
                    learning_observation_id,
                    now(),
                ),
            )
            self.store._audit(
                c,
                relation_id,
                "GROWTH_FEEDBACK_RECORDED",
                "growth_feedback",
                feedback_id,
                actor=actor,
                payload={
                    "candidate_id": candidate_id,
                    "outcome_score": observed,
                    "prediction_error": error,
                    "learning_review_required": learning_observation_id is not None,
                },
            )
        return {
            "ok": True,
            "feedback_id": feedback_id,
            "candidate_id": candidate_id,
            "outcome_score": observed,
            "expected_score": expected,
            "prediction_error": error,
            "learning_observation_id": learning_observation_id,
            "learning_review_required": learning_observation_id is not None,
            "counterpart_state_mutation": False,
        }

    def state(self, relation_id: str, *, limit: int = 100) -> dict[str, Any]:
        limit = max(1, min(500, int(limit)))
        with self.store.connect() as c:
            opportunities = c.execute(
                """
                SELECT * FROM relational_growth_opportunities
                WHERE relation_id=? ORDER BY updated_at DESC LIMIT ?
                """,
                (relation_id, limit),
            ).fetchall()
            candidates = c.execute(
                """
                SELECT * FROM relational_growth_candidates
                WHERE relation_id=? ORDER BY created_at DESC LIMIT ?
                """,
                (relation_id, limit),
            ).fetchall()
            selections = c.execute(
                """
                SELECT * FROM relational_growth_selections
                WHERE relation_id=? ORDER BY selected_at DESC LIMIT ?
                """,
                (relation_id, limit),
            ).fetchall()
            feedback = c.execute(
                """
                SELECT * FROM relational_growth_feedback
                WHERE relation_id=? ORDER BY created_at DESC LIMIT ?
                """,
                (relation_id, limit),
            ).fetchall()
        homeostasis = None
        if self.homeostasis_store is not None:
            try:
                homeostasis = self.homeostasis_store.state(limit=20)
            except (TypeError, ValueError):
                homeostasis = None
        return {
            "ok": True,
            "schema": "MSC-RELATIONAL-GROWTH-1.0",
            "relation_id": relation_id,
            "summary": {
                "opportunities": len(opportunities),
                "active": sum(1 for row in opportunities if row["status"] == "ACTIVE"),
                "candidates": len(candidates),
                "eligible_candidates": sum(1 for row in candidates if row["status"] in {"eligible", "selected"}),
                "selections": len(selections),
                "feedback": len(feedback),
            },
            "opportunities": [self._opportunity(row) for row in opportunities],
            "candidates": [self._candidate(row) for row in candidates],
            "selections": [dict(row) for row in selections],
            "feedback": [dict(row) for row in feedback],
            "homeostasis": homeostasis,
            "laws": {
                "historical_vulnerability_can_be_active_without_current_telemetry": False,
                "optimizes_counterpart_outcome": False,
                "relationship_probing_allowed": False,
                "manufactured_relationship_experiment_allowed": False,
                "automatic_execution": False,
                "actor_growth_moves_counterpart_state": False,
                "learning_feedback_requires_review": True,
            },
        }
