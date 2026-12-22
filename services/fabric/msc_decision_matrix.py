#!/usr/bin/env python3
"""Persistent Decision Evidence Matrix for MSC.

The matrix turns one cognitive cycle into several explicit review candidates and
scores the evidence supporting each candidate. Scores are transparent decision
support, not authorization. Unresolved high-severity conflicts prevent a
candidate from becoming review-ready. No candidate is executed or approved by
this store.
"""
from __future__ import annotations

import json
import sqlite3
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path

from services.storage.msc_sqlite import durable_connect
from services.fabric.msc_reasoning_uncertainty import decision_bound
from services.fabric.msc_priority_policy import priority, ordered, fair_queue, SCHEMA as PRIORITY_SCHEMA
from services.fabric.msc_decision_scoring import score as score_candidate, verify_row as verify_scoring_row, SCHEMA as SCORING_SCHEMA
from services.fabric.msc_decision_outcomes import review_outcome, verify_review_row, SCHEMA as OUTCOME_SCHEMA
from services.fabric import msc_decision_registry as registry
from services.fabric.msc_context_manifest import explicit_scope
from typing import Any


SCHEMA = "MSC-DECISION-EVIDENCE-MATRIX-1.0"


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _clamp(value: float) -> float:
    return max(0.0, min(1.0, float(value)))


class DecisionEvidenceStore:
    def __init__(self, db_path: str | Path, fabric: Any | None = None, *, cycle_engine=None):
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.fabric = fabric
        self.cycle_engine = cycle_engine
        self._lock = threading.RLock()
        self._init_db()

    def _connect(self) -> sqlite3.Connection:
        return durable_connect(self.db_path, timeout=10.0)

    def _init_db(self) -> None:
        with self._lock, self._connect() as con:
            con.executescript(
                """
                CREATE TABLE IF NOT EXISTS decision_matrices (
                    matrix_id TEXT PRIMARY KEY,
                    cycle_id TEXT NOT NULL,
                    goal TEXT NOT NULL,
                    status TEXT NOT NULL,
                    summary_json TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_decision_matrices_created ON decision_matrices(created_at DESC);
                CREATE TABLE IF NOT EXISTS decision_candidates (
                    candidate_id TEXT PRIMARY KEY,
                    matrix_id TEXT NOT NULL,
                    candidate_type TEXT NOT NULL,
                    title TEXT NOT NULL,
                    description TEXT NOT NULL,
                    steps_json TEXT NOT NULL,
                    metrics_json TEXT NOT NULL,
                    evidence_json TEXT NOT NULL,
                    blockers_json TEXT NOT NULL,
                    review_score REAL NOT NULL,
                    review_state TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    FOREIGN KEY(matrix_id) REFERENCES decision_matrices(matrix_id)
                );
                CREATE INDEX IF NOT EXISTS idx_decision_candidates_matrix ON decision_candidates(matrix_id,review_score DESC);
                CREATE TABLE IF NOT EXISTS decision_events (
                    event_id TEXT PRIMARY KEY,
                    event_type TEXT NOT NULL,
                    matrix_id TEXT,
                    payload_json TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_decision_events_created ON decision_events(created_at DESC);
                """
            )

            con.execute(registry.DDL)
            con.execute(registry.INDEX)

    def _pulse(self, strength: float, payload: dict[str, Any]) -> None:
        if self.fabric is None:
            return
        try:
            self.fabric.pulse("planning", "decision", strength=_clamp(strength), kind="decision-matrix", payload=payload)
            self.fabric.pulse("uncertainty", "decision", strength=_clamp(1.0 - strength), kind="decision-uncertainty", payload=payload)
        except (TypeError, ValueError):
            pass

    @staticmethod
    def _candidate(candidate_type: str, title: str, description: str, steps: list[str]) -> dict[str, Any]:
        return {
            "candidate_type": candidate_type,
            "title": title,
            "description": description,
            "steps": [str(x)[:2000] for x in steps[:24]],
        }

    def build(self, cycle: dict[str, Any], *, attention: dict[str, Any] | None = None,
              curiosity: dict[str, Any] | None = None,
              conflicts: dict[str, Any] | None = None) -> dict[str, Any]:
        cycle_id = str(cycle.get("cycle_id") or "").strip()
        goal = str(cycle.get("goal") or "").strip()
        if not cycle_id or not goal:
            raise ValueError("cycle_id and goal are required")

        attention = attention or {}
        curiosity = curiosity or {"items": []}
        conflicts = conflicts or {"conflicts": []}
        memory = cycle.get("memory_recall") or {}
        world = cycle.get("world_context") or {}
        logic = cycle.get("logic") or {}
        base_plan = list(cycle.get("candidate_plan") or [])
        confidence = _clamp(cycle.get("confidence") or 0.0)
        native_bound=decision_bound(cycle)
        if native_bound is not None:
            confidence=native_bound
        memory_count = int(memory.get("count") or 0)
        world_entities = len(world.get("relevant_entities") or [])
        world_error = _clamp((world.get("summary") or {}).get("average_prediction_error") or 0.0)
        open_conflicts = [x for x in (conflicts.get("conflicts") or []) if x.get("status") == "open"]
        high_conflicts = [x for x in open_conflicts if x.get("severity") == "high"]
        unresolved = list(attention.get("unresolved") or [])
        open_questions = [x for x in (curiosity.get("items") or []) if x.get("status") == "open"]
        fired_rules = int(logic.get("fired_rules") or 0)
        information=(cycle.get("evidence") or {}).get("missing_information") or {}
        information_hold=information.get("prerequisites_unresolved") is True
        constraint_receipt=(cycle.get("evidence") or {}).get("constraint_verification")
        constraint_hold=constraint_receipt is not None and (type(constraint_receipt) is not dict or constraint_receipt.get("review_hold") is not False)
        numerical_receipt=(cycle.get("evidence") or {}).get("numerical_verification")
        numerical_hold=numerical_receipt is not None and (type(numerical_receipt) is not dict or numerical_receipt.get("review_hold") is not False)
        temporal_receipt=(cycle.get("evidence") or {}).get("temporal_verification")
        temporal_hold=temporal_receipt is not None and (type(temporal_receipt) is not dict or temporal_receipt.get("review_hold") is not False)
        abstention=(cycle.get("evidence") or {}).get("abstention")
        abstention_hold=abstention is not None and (type(abstention) is not dict or abstention.get("candidate_review_permitted") is not True)

        sufficiency=(cycle.get("evidence") or {}).get("evidence_sufficiency")
        sufficiency_hold=(sufficiency is not None and (type(sufficiency) is not dict or sufficiency.get("review_hold") is not False)) or (native_bound is not None and sufficiency is None)
        safety_hold=bool(sufficiency_hold or high_conflicts or information_hold or constraint_hold or numerical_hold or temporal_hold or abstention_hold)
        normalized=(cycle.get("evidence") or {}).get("normalized_goal") or {}
        explicit_objective=normalized.get("explicit") is True and normalized.get("scope_admission_checked") is True
        candidates = [
            self._candidate(
                "bounded_plan",
                "Advance the bounded candidate plan to owner review",
                "Preserve the Brain-generated plan as a review artifact while keeping execution disabled.",
                base_plan,
            )
        ]
        if sufficiency_hold or temporal_hold or numerical_hold or constraint_hold or abstention_hold or information_hold or unresolved or open_questions or confidence < 0.55:
            questions = [str(x.get("question") or "") for x in open_questions[:6] if x.get("question")]
            candidates.append(self._candidate(
                "evidence_first",
                "Gather evidence before elevating the plan",
                "Reduce uncertainty and close the most decision-relevant information gaps before owner review.",
                ([x["request"] for x in information["checklist"]] if information_hold else questions or unresolved[:6] or ["Collect additional observations relevant to the active goal."]),
            ))
        if open_conflicts:
            candidates.append(self._candidate(
                "resolve_conflicts",
                "Resolve contradictory evidence before decision escalation",
                "Preserve competing claims and request explicit adjudication before treating the plan as decision-ready.",
                [f"Adjudicate conflict: {x.get('claim_key')}" for x in open_conflicts[:8]],
            ))
        if world_error >= 0.35 or int((world.get("summary") or {}).get("open_predictions") or 0):
            candidates.append(self._candidate(
                "validate_world_model",
                "Validate model assumptions and prediction outcomes",
                "Improve World Model calibration before relying heavily on simulated consequences.",
                [
                    "Review unresolved predictions relevant to the goal.",
                    "Compare expected states with observed outcomes.",
                    "Use prediction error as evidence before plan escalation.",
                ],
            ))

        evidence_strength = _clamp(0.35 * confidence + 0.20 * min(1.0, memory_count / 5.0) + 0.15 * min(1.0, world_entities / 4.0) + 0.15 * min(1.0, fired_rules / 3.0) + 0.15 * (1.0 - world_error))
        uncertainty = _clamp((1.0 - confidence) * 0.45 + min(1.0, len(unresolved) / 6.0) * 0.30 + min(1.0, len(open_questions) / 6.0) * 0.25)
        if native_bound is not None:
            # No count-based evidence strength or calibration boost for possibly dependent records.
            evidence_strength=native_bound
            uncertainty=max(uncertainty,1-native_bound)
        conflict_penalty = _clamp(len(open_conflicts) * 0.18 + len(high_conflicts) * 0.35)
        calibration = _clamp(1.0 - world_error)

        stored: list[dict[str, Any]] = []
        matrix_id = str(uuid.uuid4())
        now = _now()
        with self._lock, self._connect() as con:
            # Foreign keys are enforced by the shared durable SQLite policy.
            # Persist the parent matrix before candidate rows reference it.
            con.execute(
                "INSERT INTO decision_matrices VALUES(?,?,?,?,?,?)",
                (
                    matrix_id,
                    cycle_id,
                    goal,
                    "building",
                    json.dumps(
                        {
                            "candidate_count": 0,
                            "automatic_authorization": False,
                        },
                        sort_keys=True,
                    ),
                    now,
                ),
            )
            for candidate in candidates:
                ctype = candidate["candidate_type"]
                if ctype == "bounded_plan":
                    scoring=score_candidate(ctype,{"evidence_strength":evidence_strength,"world_calibration":calibration,"certainty":1.0-uncertainty,"conflict_penalty":conflict_penalty},native_bound)
                    score=scoring["score"]
                    blockers = []
                    if native_bound is not None and (cycle.get("uncertainty") or {}).get("status")=="unresolved":
                        blockers.append("Unresolved competing claims require explicit adjudication.")
                    if (cycle.get("evidence") or {}).get("claim_verification",{}).get("unsupported_applied_keys"):
                        blockers.append("Unsupported material derivations require evidence review.")
                    if sufficiency_hold:
                        blockers.append("Independent evidence sufficiency gate withheld escalation.")
                    if abstention_hold:
                        blockers.append("Abstention policy withheld substantive candidate review.")
                    if temporal_hold:
                        blockers.append("Temporal checks remain mismatched or unverified.")
                    if numerical_hold:
                        blockers.append("Numerical checks remain mismatched or unverified.")
                    if constraint_hold:
                        blockers.append("Hard constraints remain violated or unverified.")
                    if information_hold:
                        blockers.append("Required evidence checklist remains unresolved.")
                    if high_conflicts:
                        blockers.append("High-severity evidence conflict requires explicit adjudication.")
                    if confidence < 0.35:
                        blockers.append("Confidence is too low for plan escalation.")
                    review_state = "blocked" if blockers else ("review_ready" if score >= 0.55 else "evidence_needed")
                elif ctype == "resolve_conflicts":
                    scoring=score_candidate(ctype,{"conflict_review_pressure":min(.30,.08*len(open_conflicts)+.12*len(high_conflicts))})
                    score=scoring["score"]
                    blockers = []
                    review_state = "review_ready"
                elif ctype == "evidence_first":
                    scoring=score_candidate(ctype,{"uncertainty":uncertainty,"conflict_penalty":conflict_penalty})
                    score=scoring["score"]
                    blockers = []
                    review_state = "review_ready"
                else:
                    scoring=score_candidate(ctype,{"world_error":world_error,"open_predictions":1 if int((world.get("summary") or {}).get("open_predictions") or 0) else 0})
                    score=scoring["score"]
                    blockers = []
                    review_state = "review_ready"

                metrics = {
                    "decision_outcome": review_outcome({"candidate_type":ctype,"review_state":review_state,"blockers":blockers}),
                    "decision_scoring": scoring,
                    "review_priority": priority(ctype,review_state,safety_hold=safety_hold,explicit_objective=explicit_objective),
                    "evidence_strength": evidence_strength,
                    "uncertainty": uncertainty,
                    "conflict_penalty": conflict_penalty,
                    "world_calibration": calibration,
                    "cycle_confidence": confidence,
                    **({"planning_score_ceiling":native_bound,"calibrated_probability":False,"source_count_credit":False} if native_bound is not None else {}),
                }
                evidence = {
                    "memory_matches": memory_count,
                    "world_entities": world_entities,
                    "logic_rules_fired": fired_rules,
                    "open_conflicts": len(open_conflicts),
                    "high_conflicts": len(high_conflicts),
                    "unresolved_attention": len(unresolved),
                    "open_curiosity_questions": len(open_questions),
                }
                candidate_id = str(uuid.uuid4())
                con.execute(
                    "INSERT INTO decision_candidates VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
                    (candidate_id, matrix_id, ctype, candidate["title"], candidate["description"],
                     json.dumps(candidate["steps"], sort_keys=True), json.dumps(metrics, sort_keys=True),
                     json.dumps(evidence, sort_keys=True), json.dumps(blockers, sort_keys=True),
                     score, review_state, now),
                )
                stored.append({
                    "candidate_id": candidate_id,
                    **candidate,
                    "metrics": metrics,
                    "evidence": evidence,
                    "blockers": blockers,
                    "review_score": score,
                    "review_state": review_state,
                    "created_at": now,
                })

            for row in stored:
                verify_scoring_row(row)
                verify_review_row(row)
            stored=ordered(stored)
            status = "blocked_by_conflict" if high_conflicts else ("evidence_needed" if sufficiency_hold or temporal_hold or numerical_hold or constraint_hold or abstention_hold or information_hold or confidence < 0.35 else "reviewable")
            summary = {
                "candidate_count": len(stored),
                "open_conflicts": len(open_conflicts),
                "high_conflicts": len(high_conflicts),
                "unresolved_attention": len(unresolved),
                "open_curiosity_questions": len(open_questions),
                "automatic_authorization": False,
                "priority_policy": PRIORITY_SCHEMA,
                "scoring_policy": SCORING_SCHEMA,
                "outcome_policy": OUTCOME_SCHEMA,
                "top_review_candidate_id": next((x["candidate_id"] for x in stored if x["review_state"]!="blocked"),None),
            }
            native_evidence=cycle.get("evidence") or {}
            if "plan_revision" in native_evidence and "decision_outcome" in native_evidence:
                journal_receipt=registry.build(cycle,matrix_id,stored)
                registry.append(con,journal_receipt,now)
                summary["decision_registry_sha256"]=journal_receipt["registry_sha256"]
            con.execute(
                "UPDATE decision_matrices SET status=?,summary_json=? WHERE matrix_id=?",
                (status, json.dumps(summary, sort_keys=True), matrix_id),
            )
            con.execute("INSERT INTO decision_events VALUES(?,?,?,?,?)", (str(uuid.uuid4()), "MATRIX_BUILT", matrix_id, json.dumps({"cycle_id": cycle_id, **summary}, sort_keys=True), now))

        top_score = max((x["review_score"] for x in stored),default=0.0)
        self._pulse(top_score, {"matrix_id": matrix_id, "cycle_id": cycle_id, "candidates": len(stored), "high_conflicts": len(high_conflicts)})
        return {
            "ok": True,
            "schema": SCHEMA,
            "matrix_id": matrix_id,
            "cycle_id": cycle_id,
            "goal": goal,
            "status": status,
            "summary": summary,
            "candidates": stored,
            "created_at": now,
            "safety": {
                "review_score_is_authorization": False,
                "external_execution": False,
                "self_approval": False,
                "high_conflict_can_be_bypassed": False,
            },
        }

    def registry_page(self, cycle_id, *, after=0, limit=20):
        """Internal legacy-scoped inspection; no new public endpoint."""
        if not explicit_scope():
            raise PermissionError("explicit_reasoning_scope_required")
        from contextlib import closing
        with closing(sqlite3.connect(self.db_path.resolve().as_uri()+"?mode=ro",uri=True,timeout=1)) as con:
            con.execute("BEGIN")
            return registry.page(con,cycle_id,after,limit)

    def state(self, limit: int = 20) -> dict[str, Any]:
        limit = max(1, min(100, int(limit)))
        with self._lock, self._connect() as con:
            con.execute("BEGIN")
            rows = con.execute("SELECT * FROM decision_matrices ORDER BY created_at DESC,matrix_id LIMIT ?", (limit,)).fetchall()
            matrices = []
            for row in rows:
                candidates = con.execute("SELECT * FROM decision_candidates WHERE matrix_id=? ORDER BY review_score DESC", (row["matrix_id"],)).fetchall()
                matrices.append({
                    "matrix_id": row["matrix_id"],
                    "cycle_id": row["cycle_id"],
                    "goal": row["goal"],
                    "status": row["status"],
                    "summary": json.loads(row["summary_json"] or "{}"),
                    "created_at": row["created_at"],
                    "candidates": ordered([{
                        "candidate_id": c["candidate_id"],
                        "candidate_type": c["candidate_type"],
                        "title": c["title"],
                        "description": c["description"],
                        "steps": json.loads(c["steps_json"] or "[]"),
                        "metrics": json.loads(c["metrics_json"] or "{}"),
                        "evidence": json.loads(c["evidence_json"] or "{}"),
                        "blockers": json.loads(c["blockers_json"] or "[]"),
                        "review_score": float(c["review_score"]),
                        "review_state": c["review_state"],
                        "created_at": c["created_at"],
                    } for c in candidates]),
                })
            for matrix in matrices:
                for candidate in matrix["candidates"]:
                    verify_scoring_row(candidate)
                    verify_review_row(candidate)
                if "decision_registry_sha256" in matrix["summary"]:
                    saved=con.execute("SELECT receipt_json FROM decision_evidence_registry WHERE matrix_id=?",
                                      (matrix["matrix_id"],)).fetchone()
                    if saved is None:
                        raise ValueError("decision_registry_receipt_missing")
                    receipt=registry.verify_record(json.loads(saved[0]),matrix["candidates"],
                        matrix_id=matrix["matrix_id"],cycle_id=matrix["cycle_id"])
                    if receipt["registry_sha256"]!=matrix["summary"]["decision_registry_sha256"]:
                        raise ValueError("decision_registry_summary_mismatch")
            total = con.execute("SELECT COUNT(*) n FROM decision_matrices").fetchone()["n"]
            blocked = con.execute("SELECT COUNT(*) n FROM decision_matrices WHERE status='blocked_by_conflict'").fetchone()["n"]
        # Historical scores/receipts stay immutable. Current core denial state
        # is an overlay, and denied/unavailable matrices cannot be nominated.
        checked=self.cycle_engine is not None
        if checked:
            try:
                statuses=self.cycle_engine.decision_rejection_inventory([m["cycle_id"] for m in matrices])
            except (ValueError,TypeError,KeyError,AttributeError,PermissionError,OverflowError,sqlite3.Error):
                statuses={}
            if type(statuses) is not dict:
                statuses={}
            for matrix in matrices:
                state=statuses.get(matrix["cycle_id"],"unavailable")
                matrix["current_decision_status"]=state if state in ("corrected","denied","not_rejected","not_applicable") else "unavailable"
                matrix["current_rejection_status"]="not_checked"
                matrix["current_decision_status"]="not_checked" if state=="corrected" else matrix["current_decision_status"]
            eligible=[m for m in matrices[:32] if m["current_decision_status"] in ("not_rejected","not_applicable")]
        else:
            for matrix in matrices:
                matrix["current_rejection_status"]="not_checked"
            eligible=matrices[:32]
        queue=fair_queue(eligible,limit=16)
        queue["core_rejection_overlay_checked"]=checked
        queue["corrected_matrices_excluded"]=sum(m["current_decision_status"]=="corrected" for m in matrices[:32])
        queue["denied_or_unavailable_matrices_excluded"]=len(matrices[:32])-len(eligible)-queue["corrected_matrices_excluded"]
        return {
            "ok": True,
            "schema": SCHEMA,
            "summary": {"matrices": int(total), "blocked": int(blocked)},
            "recent": matrices,
            "bounded_review_queue":queue,
            "safety": {"external_execution": False, "self_approval": False, "review_score_is_authorization": False},
        }
