#!/usr/bin/env python3
"""Transparent, data-only rule engine for MSC's Logic Fabric.

Rules are JSON-like data.  No Python expressions, eval, imports, shell commands,
or arbitrary callouts are accepted.  The engine performs bounded forward
chaining over a flat fact map and records a trace for every evaluation.
"""
from __future__ import annotations

import json
import hashlib
import sqlite3
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path

from services.storage.msc_sqlite import durable_connect
from services.fabric.msc_contradiction_graph import guarded_rounds
from services.fabric.msc_counterexample_search import search as search_counterexamples
from services.fabric.msc_rule_applicability import check_condition, applicable, KINDS
from typing import Any


SCHEMA = "MSC-LOGIC-RULES-1.0"
ALLOWED_OPS = {"eq", "neq", "gt", "gte", "lt", "lte", "in", "contains", "exists"}


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _json_value(value: Any) -> Any:
    if value is None or isinstance(value, (bool, int, float, str)):
        return value
    if isinstance(value, list):
        return [_json_value(x) for x in value[:100]]
    if isinstance(value, dict):
        return {str(k)[:100]: _json_value(v) for k, v in list(value.items())[:100]}
    return str(value)[:2000]


def _compare(actual: Any, op: str, expected: Any) -> bool:
    if op == "exists":
        return (actual is not None) is bool(expected)
    if op == "eq":
        return actual == expected
    if op == "neq":
        return actual != expected
    if op in {"gt", "gte", "lt", "lte"}:
        try:
            left, right = float(actual), float(expected)
        except (TypeError, ValueError):
            return False
        return {"gt": left > right, "gte": left >= right, "lt": left < right, "lte": left <= right}[op]
    if op == "in":
        return isinstance(expected, (list, tuple, set)) and actual in expected
    if op == "contains":
        if isinstance(actual, str):
            return str(expected).lower() in actual.lower()
        if isinstance(actual, (list, tuple, set, dict)):
            return expected in actual
        return False
    return False


DEFAULT_RULES = (
    {
        "name": "High risk requires owner approval",
        "priority": 100,
        "when": [{"fact": "risk_level", "op": "in", "value": ["high", "critical"]}],
        "then": {"requires_human_approval": True, "action_gate": "hold", "may_execute": False},
        "notes": "Conservative safety default for high-risk candidate actions.",
    },
    {
        "name": "Low confidence requests more evidence",
        "priority": 90,
        "when": [{"fact": "confidence", "op": "lt", "value": 0.5}],
        "then": {"needs_more_evidence": True},
        "notes": "Prevents weak associative results from being treated as settled conclusions.",
    },
    {
        "name": "Retrieved memories mark prior knowledge",
        "priority": 70,
        "when": [{"fact": "memory_matches", "op": "gte", "value": 1}],
        "then": {"has_prior_knowledge": True},
        "notes": "Records that the current cycle found related durable memory.",
    },
    {
        "name": "Held action cannot execute",
        "priority": 110,
        "when": [{"fact": "action_gate", "op": "eq", "value": "hold"}],
        "then": {"may_execute": False},
        "notes": "Hardens a held candidate action into a non-executable state.",
    },
)


class LogicRuleStore:
    def __init__(self, db_path: str | Path):
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._init_db()

    def _connect(self) -> sqlite3.Connection:
        return durable_connect(self.db_path, timeout=10.0)

    def _init_db(self) -> None:
        with self._lock, self._connect() as con:
            con.executescript(
                """
                CREATE TABLE IF NOT EXISTS logic_rules (
                    rule_id TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    priority INTEGER NOT NULL,
                    enabled INTEGER NOT NULL,
                    when_json TEXT NOT NULL,
                    then_json TEXT NOT NULL,
                    notes TEXT NOT NULL,
                    builtin INTEGER NOT NULL DEFAULT 0,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS logic_evaluations (
                    evaluation_id TEXT PRIMARY KEY,
                    facts_json TEXT NOT NULL,
                    result_json TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_logic_rules_priority ON logic_rules(enabled, priority DESC);
                CREATE INDEX IF NOT EXISTS idx_logic_eval_created ON logic_evaluations(created_at DESC);
                """
            )
            if con.execute("SELECT COUNT(*) FROM logic_rules").fetchone()[0] == 0:
                for spec in DEFAULT_RULES:
                    self._insert_rule(con, builtin=True, **spec)

    def _validate_conditions(self, conditions: Any) -> list[dict[str, Any]]:
        if not isinstance(conditions, list) or not conditions:
            raise ValueError("when must be a non-empty list")
        if len(conditions) > 32:
            raise ValueError("a rule may contain at most 32 conditions")
        out: list[dict[str, Any]] = []
        for raw in conditions:
            if not isinstance(raw, dict):
                raise ValueError("each condition must be an object")
            fact = str(raw.get("fact") or "").strip()[:120]
            op = str(raw.get("op") or "eq").strip().lower()
            if not fact:
                raise ValueError("condition fact is required")
            if op not in ALLOWED_OPS:
                raise ValueError(f"unsupported operator: {op}")
            kind=raw.get("kind","premise")
            if type(kind) is not str or kind not in KINDS:
                raise ValueError("invalid rule condition kind")
            if op=="exists" and type(raw.get("value")) is not bool:
                raise ValueError("exists requires a boolean operand")
            out.append({"fact": fact, "op": op, "value": _json_value(raw.get("value")), **({"kind":kind} if kind!="premise" else {})})
        if not any(x.get("kind","premise")=="premise" for x in out):
            raise ValueError("rule requires at least one positive premise")
        return out

    def _validate_conclusions(self, conclusions: Any) -> dict[str, Any]:
        if not isinstance(conclusions, dict) or not conclusions:
            raise ValueError("then must be a non-empty object")
        if len(conclusions) > 32:
            raise ValueError("a rule may derive at most 32 facts")
        return {str(k).strip()[:120]: _json_value(v) for k, v in conclusions.items() if str(k).strip()}

    def _insert_rule(self, con: sqlite3.Connection, *, name: str, priority: int, when: Any,
                     then: Any, notes: str = "", builtin: bool = False) -> dict[str, Any]:
        name = str(name or "").strip()[:200]
        if not name:
            raise ValueError("rule name is required")
        priority = max(-1000, min(1000, int(priority)))
        conditions = self._validate_conditions(when)
        conclusions = self._validate_conclusions(then)
        now = _now()
        rule_id = str(uuid.uuid4())
        con.execute(
            "INSERT INTO logic_rules VALUES(?,?,?,?,?,?,?,?,?,?)",
            (rule_id, name, priority, 1, json.dumps(conditions, sort_keys=True),
             json.dumps(conclusions, sort_keys=True), str(notes or "")[:4000], int(builtin), now, now),
        )
        return self._row_to_rule(con.execute("SELECT * FROM logic_rules WHERE rule_id=?", (rule_id,)).fetchone())

    @staticmethod
    def _row_to_rule(row: sqlite3.Row) -> dict[str, Any]:
        item = dict(row)
        item["enabled"] = bool(item["enabled"])
        item["builtin"] = bool(item["builtin"])
        item["when"] = json.loads(item.pop("when_json"))
        item["then"] = json.loads(item.pop("then_json"))
        return item

    def create_rule(self, *, name: str, when: Any, then: Any, priority: int = 50, notes: str = "") -> dict[str, Any]:
        with self._lock, self._connect() as con:
            return {"ok": True, "rule": self._insert_rule(con, name=name, priority=priority, when=when, then=then, notes=notes)}

    def set_enabled(self, rule_id: str, enabled: bool) -> dict[str, Any]:
        with self._lock, self._connect() as con:
            row = con.execute("SELECT * FROM logic_rules WHERE rule_id=?", (str(rule_id),)).fetchone()
            if not row:
                raise ValueError("rule not found")
            con.execute("UPDATE logic_rules SET enabled=?,updated_at=? WHERE rule_id=?", (int(bool(enabled)), _now(), rule_id))
            updated = con.execute("SELECT * FROM logic_rules WHERE rule_id=?", (rule_id,)).fetchone()
        return {"ok": True, "rule": self._row_to_rule(updated)}

    def rules(self) -> list[dict[str, Any]]:
        with self._lock, self._connect() as con:
            return [self._row_to_rule(row) for row in con.execute(
                "SELECT * FROM logic_rules ORDER BY enabled DESC, priority DESC, created_at ASC"
            ).fetchall()]

    def evaluate(self, facts: dict[str, Any], *, max_rounds: int = 8, protected_keys=(), blocked_key=None, preserve_conflicts=False) -> dict[str, Any]:
        if not isinstance(facts, dict):
            raise ValueError("facts must be an object")
        max_rounds = max(1, min(16, int(max_rounds)))
        current = {str(k)[:120]: _json_value(v) for k, v in list(facts.items())[:300]}
        protected = frozenset(protected_keys)
        trace: list[dict[str, Any]] = []
        fired: set[str] = set()
        rules = self.rules()
        # Hash the actual evaluated rule projection, not a separate later read.
        rule_projection = {"complete":False,"sha256":None,"count":len(rules)}
        if len(rules)<=1000:
            try:
                raw = json.dumps(rules,sort_keys=True,separators=(",",":"),ensure_ascii=True,allow_nan=False).encode("ascii")
                if len(raw)<=1048576:
                    rule_projection.update(complete=True,sha256=hashlib.sha256(raw).hexdigest())
            except (TypeError,ValueError,RecursionError,OverflowError):
                pass

        contested_keys=[]
        derivations_held=False
        if preserve_conflicts:
            if len(facts)>300 or len(rules)>1000 or not rule_projection["complete"]:
                raise ValueError("native_rule_input_budget_exceeded")
            current,trace,contested_keys,derivations_held=guarded_rounds(facts,rules,max_rounds,protected,blocked_key,_compare)
        else:
            for round_no in range(1, max_rounds + 1):
                changed = False
                for rule in rules:
                    if not rule["enabled"] or rule["rule_id"] in fired:
                        continue
                    checks = [check_condition(current,condition) for condition in rule["when"]]
                    if not applicable(checks):
                        continue
                    derived, held = {}, {}
                    proposed = dict(rule["then"])
                    for key, value in proposed.items():
                        if (blocked_key is not None and blocked_key(key)) or key in protected:
                            if key not in current or current[key] != value:
                                held[key] = value
                            continue
                        if key not in current or current[key] != value:
                            current[key] = value
                            derived[key] = value
                            changed = True
                    fired.add(rule["rule_id"])
                    trace.append({
                        "round": round_no,
                        "rule_id": rule["rule_id"],
                        "name": rule["name"],
                        "priority": rule["priority"],
                        "checks": checks,
                        "derived": derived,
                        "proposed": proposed,
                        "held": held,
                    })
                if not changed:
                    break

        evaluation_id = str(uuid.uuid4())
        result = {
            "schema": SCHEMA,
            "evaluation_id": evaluation_id,
            "rule_set_projection": rule_projection,
            "facts": current,
            "trace": trace,
            "fired_rules": len(trace),
            "contradiction_guard": {"enabled":preserve_conflicts,"contested_keys":contested_keys,
                "all_rule_derivations_held":derivations_held,"automatic_winner":None},
            **({"counterexample_search":search_counterexamples(rules,current,_compare)} if preserve_conflicts else {}),
            "bounded": True,
            "external_execution": False,
        }
        with self._lock, self._connect() as con:
            con.execute(
                "INSERT INTO logic_evaluations VALUES(?,?,?,?)",
                (evaluation_id, json.dumps(facts, sort_keys=True), json.dumps(result, sort_keys=True), _now()),
            )
        return result

    def state(self) -> dict[str, Any]:
        rules = self.rules()
        with self._lock, self._connect() as con:
            evaluations = con.execute("SELECT COUNT(*) FROM logic_evaluations").fetchone()[0]
        return {
            "ok": True,
            "schema": SCHEMA,
            "rules": rules,
            "summary": {
                "rules": len(rules),
                "enabled": sum(1 for rule in rules if rule["enabled"]),
                "builtin": sum(1 for rule in rules if rule["builtin"]),
                "evaluations": evaluations,
            },
            "operators": sorted(ALLOWED_OPS),
            "safety": {"eval_used": False, "arbitrary_code": False, "external_execution": False},
        }
