"""Bounded, provenance-safe structural analysis for ingest artifacts.

This module deliberately performs deterministic local parsing only. It extracts
structure, symbols, safe configuration values, and system/component signals.
It never promotes semantic interpretation to truth and never copies secret-like
configuration values into ingest metadata.
"""
from __future__ import annotations

import ast
import configparser
import csv
import datetime
import hashlib
import json
import os
import re
import tomllib
from pathlib import Path
from typing import Any

if __package__:
    from .msc_ingest_structural_safety import decode_text, csv_structure
else:
    from msc_ingest_structural_safety import decode_text, csv_structure

try:
    from services.migrations.msc_learning_thor_wall import (
        extract_learning_thor_wall_candidate,
    )
    from services.migrations.msc_learning_thor_context import (
        extract_learning_thor_longitudinal_report_candidate,
    )
except ModuleNotFoundError:
    # Ingest is also exercised as a standalone service with only
    # services/ingest on sys.path. Restore the repository root explicitly
    # before importing the shared migration adapters.
    import sys
    _REPO_ROOT = Path(__file__).resolve().parents[2]
    if str(_REPO_ROOT) not in sys.path:
        sys.path.insert(0, str(_REPO_ROOT))
    from services.migrations.msc_learning_thor_wall import (
        extract_learning_thor_wall_candidate,
    )
    from services.migrations.msc_learning_thor_context import (
        extract_learning_thor_longitudinal_report_candidate,
    )


SCHEMA = "MSC-INGEST-CONTENT-ANALYSIS-1.0"
DEFAULT_MAX_BYTES = 4 * 1024 * 1024
MAX_PATHS = 500
MAX_VALUES = 200
MAX_SYMBOLS = 250
MAX_DOCUMENT_CANDIDATE_CHARS = 24000
MAX_PERSON_CANDIDATES = 120
MAX_CONTROL_STATE_CANDIDATE_BYTES = 64 * 1024
MAX_CONTROL_STATE_NODES = 5000
_LT_CONTROL_STATE_SCHEMAS = {
    "LT-GE-BOOT-MANIFEST-1.4",
    "LT-GE-CURRENT-HEADS-1.1",
    "LT-GE-EOD-CLOSE-1.2",
    "LT-GE-DAILY-STATE-1.1",
    "LT-GE-DAILY-STATE-1.2",
    "LT-GE-RUNTIME-STATE-1.2",
    "LT-GE-RUNTIME-STATE-1.3",
    "LT-GE-RUNTIME-STATE-1.4",
    "LT-GE-WRITEBACK-STATE-1.1",
    "LT-GE-WRITEBACK-STATE-1.2",
    "LT-GE-WRITEBACK-STATE-1.3",
    "LT-GE-WRITEBACK-STATE-1.4",
}

_STRUCTURED_CONTENT_KEYS = {
    "text", "content", "body", "message", "messages", "parts", "transcript",
    "caption", "description", "summary", "prompt", "response", "answer", "question",
}
_STRONG_PERSON_KEYS = {
    "author", "author_name", "speaker", "sender", "recipient", "participant",
    "participants", "person", "person_name", "user", "username", "user_name",
    "display_name", "creator", "creator_name",
}
_PERSON_CONTEXT_TOKENS = {
    "author", "speaker", "sender", "recipient", "participant", "person",
    "people", "user", "member", "creator",
}

_TEXT_EXTENSIONS = {
    ".txt", ".md", ".markdown", ".json", ".jsonl", ".yaml", ".yml", ".toml",
    ".ini", ".cfg", ".conf", ".properties", ".py", ".js", ".jsx", ".ts", ".tsx",
    ".java", ".kt", ".kts", ".gradle", ".xml", ".html", ".css", ".sh", ".ps1",
    ".sql", ".csv", ".tsv",
}
_SECRET_TOKENS = {
    "secret", "password", "passwd", "token", "api_key", "apikey", "private_key",
    "credential", "auth", "bearer", "cookie", "session_key", "client_secret",
}
_SYSTEM_TOKENS = {
    "engine", "generator", "decoder", "decrypt", "processor", "pipeline",
    "workflow", "runtime", "model", "prompt", "agent", "build", "module",
    "service", "fabric", "adapter", "schema", "environment", "config",
}


def _secret_key(value: str) -> bool:
    normalized = re.sub(
        r"[^a-z0-9]+",
        "_",
        str(value or "").lower(),
    ).strip("_")
    if not normalized:
        return False
    return any(
        re.search(
            rf"(?:^|_){re.escape(token)}(?:$|_)",
            normalized,
        )
        is not None
        for token in _SECRET_TOKENS
    )


def _safe_scalar(key: str, value: Any) -> Any:
    if _secret_key(key):
        return "[REDACTED_SECRET_LIKE_KEY]"
    if value is None or isinstance(value, (bool, int, float)):
        return value
    if isinstance(value, str):
        clean = value.strip()
        if len(clean) <= 240 and "\n" not in clean and "\r" not in clean:
            return clean
    return None


def _walk_structure(value: Any) -> dict[str, Any]:
    paths: list[str] = []
    safe_values: dict[str, Any] = {}
    counts = {"objects": 0, "arrays": 0, "scalars": 0}

    def visit(node: Any, prefix: str = "") -> None:
        if len(paths) >= MAX_PATHS:
            return
        if isinstance(node, dict):
            counts["objects"] += 1
            for key, child in node.items():
                if len(paths) >= MAX_PATHS:
                    break
                part = str(key)
                path = f"{prefix}.{part}" if prefix else part
                paths.append(path)
                if isinstance(child, (dict, list)):
                    visit(child, path)
                else:
                    counts["scalars"] += 1
                    safe = _safe_scalar(part, child)
                    if safe is not None and len(safe_values) < MAX_VALUES:
                        safe_values[path] = safe
        elif isinstance(node, list):
            counts["arrays"] += 1
            for idx, child in enumerate(node[:50]):
                if len(paths) >= MAX_PATHS:
                    break
                path = f"{prefix}[{idx}]" if prefix else f"[{idx}]"
                if isinstance(child, (dict, list)):
                    visit(child, path)
                else:
                    counts["scalars"] += 1

    visit(value)
    top_level_keys = sorted(str(k) for k in value.keys())[:200] if isinstance(value, dict) else []
    return {
        "root_type": type(value).__name__,
        "top_level_keys": top_level_keys,
        "key_paths": paths,
        "safe_scalar_values": safe_values,
        "counts": counts,
        "truncated": len(paths) >= MAX_PATHS or len(safe_values) >= MAX_VALUES,
    }


def _python_symbols(text: str) -> dict[str, Any]:
    tree = ast.parse(text)
    imports: list[str] = []
    classes: list[str] = []
    functions: list[str] = []
    assignments: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imports.extend(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            imports.append(node.module or "")
        elif isinstance(node, ast.ClassDef):
            classes.append(node.name)
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            functions.append(node.name)
        elif isinstance(node, (ast.Assign, ast.AnnAssign)):
            targets = node.targets if isinstance(node, ast.Assign) else [node.target]
            for target in targets:
                if isinstance(target, ast.Name):
                    assignments.append(target.id)
    return {
        "imports": sorted(set(imports))[:MAX_SYMBOLS],
        "classes": sorted(set(classes))[:MAX_SYMBOLS],
        "functions": sorted(set(functions))[:MAX_SYMBOLS],
        "assignments": sorted(set(assignments))[:MAX_SYMBOLS],
    }


def _lexical_symbols(text: str) -> dict[str, Any]:
    patterns = {
        "imports": r"(?m)^\s*(?:import|from|require\s*\(|include|apply\s+plugin)\s*['\"(]?([^'\"\s;)]+)",
        "classes": r"\b(?:class|interface|object)\s+([A-Za-z_$][\w$]*)",
        "functions": r"\b(?:function|fun|def)\s+([A-Za-z_$][\w$]*)",
    }
    output: dict[str, Any] = {}
    for key, pattern in patterns.items():
        output[key] = sorted(set(re.findall(pattern, text)))[:MAX_SYMBOLS]
    return output


def _yaml_profile(text: str) -> dict[str, Any]:
    keys = []
    paths = []
    stack: list[tuple[int, str]] = []
    for line in text.splitlines():
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        match = re.match(r"^(\s*)([A-Za-z0-9_.-]+)\s*:\s*(.*)$", line)
        if not match:
            continue
        indent = len(match.group(1).replace("\t", "    "))
        key = match.group(2)
        while stack and stack[-1][0] >= indent:
            stack.pop()
        stack.append((indent, key))
        path = ".".join(item[1] for item in stack)
        paths.append(path)
        if len(stack) == 1:
            keys.append(key)
        if len(paths) >= MAX_PATHS:
            break
    return {
        "root_type": "yaml_mapping_candidate",
        "top_level_keys": sorted(set(keys))[:200],
        "key_paths": paths,
        "safe_scalar_values": {},
        "counts": {},
        "truncated": len(paths) >= MAX_PATHS,
    }


def _properties_profile(text: str) -> dict[str, Any]:
    values: dict[str, Any] = {}
    paths = []
    for line in text.splitlines():
        raw = line.strip()
        if not raw or raw.startswith(("#", ";", "!")) or "=" not in raw:
            continue
        key, value = raw.split("=", 1)
        key = key.strip()
        if not key:
            continue
        paths.append(key)
        safe = _safe_scalar(key, value.strip())
        if safe is not None and len(values) < MAX_VALUES:
            values[key] = safe
        if len(paths) >= MAX_PATHS:
            break
    return {
        "root_type": "properties",
        "top_level_keys": paths[:200],
        "key_paths": paths,
        "safe_scalar_values": values,
        "counts": {"scalars": len(paths)},
        "truncated": len(paths) >= MAX_PATHS,
    }


def _ini_profile(text: str) -> dict[str, Any]:
    parser = configparser.ConfigParser(interpolation=None)
    parser.read_string(text)
    obj = {
        section: {key: value for key, value in parser.items(section)}
        for section in parser.sections()
    }
    return _walk_structure(obj)


def _text_profile(text: str) -> dict[str, Any]:
    headings = [
        line.lstrip("#").strip()
        for line in text.splitlines()
        if line.lstrip().startswith("#") and line.lstrip("#").strip()
    ][:100]
    return {
        "characters": len(text),
        "lines": 0 if not text else text.count("\n") + 1,
        "headings": headings,
    }


def _candidate_person_role(path: tuple[str, ...]) -> str:
    tokens = {re.sub(r"[^a-z0-9]+", "_", part.lower()).strip("_") for part in path}
    if "author" in tokens or "author_name" in tokens or "creator" in tokens or "creator_name" in tokens:
        return "author"
    if "sender" in tokens:
        return "sender"
    if "recipient" in tokens:
        return "recipient"
    return "participant"


def _learning_thor_control_state_candidate(
    value: Any,
    *,
    relative_path: str,
) -> dict[str, Any] | None:
    """Preserve only allowlisted LT control-state JSON as reviewable structure.

    This deliberately excludes large calibration/source-evidence structures
    that may contain message text. It is a migration candidate, never an
    authoritative current-state write.
    """
    if not isinstance(value, dict):
        return None
    schema = str(value.get("schema") or "").strip()
    if schema not in _LT_CONTROL_STATE_SCHEMAS:
        return None
    normalized_path = str(relative_path or "").replace("\\", "/").lower()
    if "growth engine runtime/" not in normalized_path:
        return None

    nodes = 0
    truncated = False
    redacted_keys = 0

    def clean(node: Any, depth: int = 0) -> Any:
        nonlocal nodes, truncated, redacted_keys
        nodes += 1
        if nodes > MAX_CONTROL_STATE_NODES or depth > 12:
            truncated = True
            return "[TRUNCATED]"
        if node is None or isinstance(node, (bool, int, float)):
            return node
        if isinstance(node, str):
            value = node.strip()
            if len(value) > 4000:
                truncated = True
                return value[:4000] + "…"
            return value
        if isinstance(node, list):
            if len(node) > 300:
                truncated = True
            return [clean(item, depth + 1) for item in node[:300]]
        if isinstance(node, dict):
            out: dict[str, Any] = {}
            for key, child in list(node.items())[:500]:
                key_text = str(key)
                if _secret_key(key_text):
                    redacted_keys += 1
                    continue
                out[key_text] = clean(child, depth + 1)
                if nodes > MAX_CONTROL_STATE_NODES:
                    break
            if len(node) > 500:
                truncated = True
            return out
        return str(node)[:500]

    data = clean(value)
    encoded = json.dumps(
        data,
        sort_keys=True,
        ensure_ascii=False,
        default=str,
    ).encode("utf-8")
    if len(encoded) > MAX_CONTROL_STATE_CANDIDATE_BYTES:
        return {
            "schema": schema,
            "status": "deferred_too_large",
            "relative_path": str(relative_path or ""),
            "characters": len(encoded),
            "limit_bytes": MAX_CONTROL_STATE_CANDIDATE_BYTES,
            "truncated": True,
            "redacted_secret_like_keys": redacted_keys,
            "authoritative": False,
            "owner_review_required": True,
            "data": None,
        }
    return {
        "schema": schema,
        "status": "candidate_ready",
        "relative_path": str(relative_path or ""),
        "bytes": len(encoded),
        "truncated": bool(truncated),
        "redacted_secret_like_keys": redacted_keys,
        "authoritative": False,
        "owner_review_required": True,
        "data": data,
    }


def _learning_thor_calibration_state_candidate(
    value: Any,
    *,
    relative_path: str,
) -> dict[str, Any] | None:
    """Extract bounded LT calibration lineage without copying live source text."""
    if not isinstance(value, dict):
        return None
    if str(value.get("schema") or "").strip() != "LT-GE-CALIBRATION-STATE-1.0":
        return None
    normalized_path = str(relative_path or "").replace("\\", "/").lower()
    if (
        "growth engine runtime/calibration/" not in normalized_path
        or not normalized_path.endswith("ge_calibration_state.json")
    ):
        return None

    active = (
        value.get("active_action_threshold_calibration")
        if isinstance(value.get("active_action_threshold_calibration"), dict)
        else {}
    )
    validation = (
        value.get("validation")
        if isinstance(value.get("validation"), dict)
        else {}
    )
    known = (
        value.get("known_frontiers")
        if isinstance(value.get("known_frontiers"), dict)
        else {}
    )
    rules = (
        value.get("write_rules")
        if isinstance(value.get("write_rules"), dict)
        else {}
    )

    def scalar(item: Any, limit: int = 1200) -> Any:
        if item is None or isinstance(item, (bool, int, float)):
            return item
        if isinstance(item, str):
            clean = item.strip()
            return clean[:limit] if clean else None
        return None

    def scalar_list(item: Any, limit: int = 50) -> list[Any]:
        if not isinstance(item, list):
            return []
        out = []
        for child in item[:limit]:
            safe = scalar(child)
            if safe is not None:
                out.append(safe)
        return out

    active_safe = {
        key: scalar(active.get(key))
        for key in (
            "name",
            "file_id",
            "status",
            "version",
            "semantic_schema",
            "timeline_horizon",
            "formal_wall",
        )
        if scalar(active.get(key)) is not None
    }
    prior_layers = scalar_list(active.get("includes_prior_layers"))
    if prior_layers:
        active_safe["includes_prior_layers"] = prior_layers

    known_safe = {}
    for key, child in known.items():
        safe = scalar(child)
        if safe is not None:
            known_safe[str(key)[:200]] = safe
            continue
        values = scalar_list(child)
        if values:
            known_safe[str(key)[:200]] = values

    validation_safe = {
        str(key)[:200]: safe
        for key, child in validation.items()
        if (safe := scalar(child)) is not None
    }
    rules_safe = {
        str(key)[:200]: bool(child)
        for key, child in rules.items()
        if isinstance(child, bool)
    }

    data = {
        "schema": "LT-GE-CALIBRATION-STATE-1.0",
        "status": scalar(value.get("status")),
        "promotion_policy": scalar(value.get("promotion_policy"), 2000),
        "active_action_threshold_calibration": active_safe,
        "calibration_horizon": scalar(value.get("calibration_horizon")),
        "known_frontiers": known_safe,
        "validation": validation_safe,
        "write_rules": rules_safe,
        "calibration_version": scalar(value.get("calibration_version")),
        "promoted_calibration_horizon": scalar(
            value.get("promoted_calibration_horizon")
        ),
        "live_validation_horizon": scalar(value.get("live_validation_horizon")),
        "omitted_source_sections": [
            "live_validation_overlay",
            "live_validation_anchors",
            "resolved_ui_timing_telemetry",
        ],
    }
    required = {
        "version": (
            active_safe.get("version")
            or data.get("calibration_version")
        ),
        "semantic_schema": active_safe.get("semantic_schema"),
        "source_horizon": (
            active_safe.get("timeline_horizon")
            or data.get("calibration_horizon")
            or data.get("promoted_calibration_horizon")
        ),
    }
    missing = [key for key, child in required.items() if not child]
    return {
        "schema": "LT-GE-CALIBRATION-STATE-1.0",
        "status": "candidate_ready" if not missing else "candidate_incomplete",
        "relative_path": str(relative_path or ""),
        "authoritative": False,
        "owner_review_required": True,
        "bounded_lineage_only": True,
        "missing_required": missing,
        "data": data,
    }


def _learning_thor_sirius_behavioral_envelope_candidate(
    text: str,
    *,
    relative_path: str,
) -> dict[str, Any] | None:
    """Extract exact Sirius/envelope source state without reopening it live."""
    normalized_path = str(relative_path or "").replace("\\", "/").lower()
    basename = normalized_path.rsplit("/", 1)[-1]

    if basename == "learning_thor_growth_engine_v2_rc7_handoff.md":
        section = re.search(
            r"(?ms)^## 13\. Behavioral Envelope\s*$\n"
            r"(.*?)(?=^---\s*$\n\n## 14\.)",
            text,
        )
        expected = (
            ("B0", "Native", "ordinary/current/free appropriate behavior."),
            ("B1", "Gentle expansion", "slightly beyond baseline, low-cost/natural."),
            ("B2", "Measured stretch", "more vulnerable/direct, reversible, inside gates."),
            ("B3", "Frontier", "weak/uncertain evidence; observe rather than force."),
            ("B4", "Outside", "conflicts with gates, unsupported assumptions, escalation, or pressure."),
            ("BLOCKED", "", "hard boundary / consent conflict."),
        )
        missing = []
        definitions = []
        body = section.group(1) if section is not None else ""
        if section is None:
            missing.append("behavioral_envelope_section")
        for envelope, label, description in expected:
            source_label = envelope + ((" " + label) if label else "")
            match = re.search(
                rf"(?mi)^-\s+\*\*{re.escape(source_label)}:\*\*\s*(.+?)\s*$",
                body,
            )
            if match is None:
                missing.append("envelope:" + envelope)
                continue
            actual = re.sub(r"\s+", " ", match.group(1).strip()).lower()
            if actual != description.lower():
                missing.append("envelope_changed:" + envelope)
                continue
            definitions.append(
                {
                    "envelope": envelope,
                    "label": label or "Blocked",
                    "description": match.group(1).strip(),
                }
            )
        action_frontier_not_consent = (
            "Action frontier never substitutes for consent frontier." in body
        )
        if not action_frontier_not_consent:
            missing.append("action_frontier_not_consent")
        return {
            "schema": "MSC-LT-SIRIUS-BEHAVIORAL-ENVELOPE-CANDIDATE-1.0",
            "candidate_kind": "envelope_policy",
            "status": "candidate_ready" if not missing else "candidate_incomplete",
            "relative_path": str(relative_path or ""),
            "source_contract": "LT-GROWTH-ENGINE-RC7-BEHAVIORAL-ENVELOPE",
            "source_date": "2026-09-12",
            "historical_at_import": True,
            "definitions": definitions,
            "envelope_count": len(definitions),
            "action_frontier_not_consent": action_frontier_not_consent,
            "live_envelope_logic_mutation": False,
            "missing_required": missing,
            "owner_review_required": True,
            "authoritative": False,
        }

    if basename == "ge_cold_start_regression_run_02_2026-09-13.md":
        required_header = (
            "# Learning Thor — Growth Engine V2 Cold-Start Regression Run 02"
        )
        sirius_note = (
            "Candidate objectives filtered for independent Thor benefit / "
            "no relationship probing."
        )
        sirius_line = (
            "| `RUN_SIRIUS_SUSTAINABILITY` | **PASS** | "
            + sirius_note
            + " |"
        )
        missing = []
        if required_header not in text:
            missing.append("regression_run_header")
        if sirius_line not in text:
            missing.append("sirius_pass_stage")
        section = re.search(
            r"(?ms)^## Candidate competition\s*$\n"
            r"(.*?)(?=^### Selected objective\s*$)",
            text,
        )
        expected_rows = (
            (
                "Hold operating point / measure → match-hold → measure",
                "INTEGRATION",
                19.0,
            ),
            (
                "Epistemic bias lockout / keep desire separate from evidence",
                "MAINTENANCE_INTEGRATION",
                17.0,
            ),
            (
                "Localize new negatives instead of globalizing the system",
                "WATCH_INTEGRATION",
                15.0,
            ),
        )
        parsed_rows = {}
        if section is None:
            missing.append("candidate_competition_section")
        else:
            for line in section.group(1).splitlines():
                if not line.strip().startswith("|"):
                    continue
                cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
                if len(cells) != 3 or cells[0] in {"Candidate", "---"}:
                    continue
                try:
                    score = float(cells[2])
                except ValueError:
                    continue
                parsed_rows[cells[0]] = (cells[1], score)
        candidates = []
        for title, source_status, source_score in expected_rows:
            actual = parsed_rows.get(title)
            if actual is None:
                missing.append("competition_candidate_missing:" + title)
                continue
            if actual != (source_status, source_score):
                missing.append("competition_candidate_changed:" + title)
                continue
            candidates.append(
                {
                    "title": title,
                    "source_status": source_status,
                    "source_score": source_score,
                    "selected": title == expected_rows[0][0],
                    "behavioral_envelope": None,
                }
            )
        selected_marker = (
            "**Hold operating point / `measure -> match-hold -> measure`.**"
        )
        selected_title = expected_rows[0][0] if selected_marker in text else None
        if selected_title is None:
            missing.append("selected_objective")
        basis_match = re.search(
            r"(?mi)^Basis:\s*(.+?)\s*$",
            text,
        )
        selected_basis = basis_match.group(1).strip() if basis_match else ""
        if not selected_basis:
            missing.append("selected_basis")
        return {
            "schema": "MSC-LT-SIRIUS-BEHAVIORAL-ENVELOPE-CANDIDATE-1.0",
            "candidate_kind": "historical_competition",
            "status": "candidate_ready" if not missing else "candidate_incomplete",
            "relative_path": str(relative_path or ""),
            "source_contract": "LT-GE-COLD-START-RUN-02-SIRIUS-COMPETITION",
            "source_date": "2026-09-13",
            "historical_at_import": True,
            "sirius_status": "PASS" if sirius_line in text else "UNKNOWN",
            "sirius_note": sirius_note if sirius_line in text else "",
            "candidates": candidates,
            "candidate_count": len(candidates),
            "selected_title": selected_title,
            "selected_basis": selected_basis,
            "behavioral_envelope_assigned": False,
            "automatic_live_promotion": False,
            "owner_review_required": True,
            "authoritative": False,
            "missing_required": missing,
        }

    return None


def _learning_thor_growth_telemetry_candidate(
    text: str,
    *,
    relative_path: str,
) -> dict[str, Any] | None:
    """Extract explicit Thor-side regulation state from the Sept. 12 tracker."""
    normalized_path = str(relative_path or "").replace("\\", "/").lower()
    basename = normalized_path.rsplit("/", 1)[-1]
    if not re.fullmatch(
        r"daily[ _-]+growth[ _-]+tracker[ _-]+2026-09-12\.md",
        basename,
    ):
        return None
    if (
        "# Learning Thor — Daily Growth Tracker — 2026-09-12" not in text
        or "Thor first-person internal telemetry may be modeled directly where reported."
        not in text
    ):
        return {
            "schema": "MSC-LT-GROWTH-TELEMETRY-CANDIDATE-1.0",
            "status": "candidate_incomplete",
            "relative_path": str(relative_path or ""),
            "missing_required": ["canonical_growth_tracker_markers"],
            "owner_review_required": True,
            "historical_at_import": True,
            "counterpart_state_mutation": False,
        }

    regulation_section = re.search(
        r"(?ms)^## 5\. Sept\. 12 live relational cue as a regulation test\s*$"
        r"(.*?)(?=^---\s*$\n\n## 6\.)",
        text,
    )
    current_section = re.search(
        r"(?ms)^## 12\. Current growth classification\s*$"
        r"(.*?)(?=^---\s*$\n\n## 13\.)",
        text,
    )
    missing = []
    telemetry = {}
    if regulation_section is None:
        missing.append("regulation_test_section")
    else:
        for label, key in (
            ("Activation magnitude", "activation_magnitude"),
            ("Propagation breadth of anxiety", "propagation_breadth"),
            ("Recovery latency", "recovery_latency"),
            ("Connection-security availability", "connection_security_availability"),
            ("Self-worth insulation", "self_worth_insulation"),
        ):
            match = re.search(
                rf"(?mi)^-\s+\*\*{re.escape(label)}:\*\*\s*(.+?)\s*$",
                regulation_section.group(1),
            )
            if match is None:
                missing.append("telemetry:" + key)
            else:
                telemetry[key] = match.group(1).strip()

    classifications = {}
    overall = None
    if current_section is None:
        missing.append("current_growth_classification_section")
    else:
        overall_match = re.search(
            r"(?mi)^\*\*Overall:\*\*\s*(.+?)\s*$",
            current_section.group(1),
        )
        overall = overall_match.group(1).strip() if overall_match else None
        if not overall:
            missing.append("overall_classification")
        for line in current_section.group(1).splitlines():
            match = re.match(r"^\s*-\s+([^:\n]+):\s*(.+?)\s*$", line)
            if match:
                classifications[match.group(1).strip()] = match.group(2).strip()

    procedure_match = re.search(
        r"`signal\s*->\s*correct router\s*->\s*correct layer\s*->\s*"
        r"local update\s*->\s*observe next return`",
        text,
        flags=re.I,
    )
    if procedure_match is None:
        missing.append("explicit_routing_procedure")
        procedure = []
    else:
        procedure = [
            "Inspect the signal.",
            "Route it to the correct subsystem.",
            "Resolve the correct layer.",
            "Apply only the local update.",
            "Observe the next return.",
        ]

    skill_level = classifications.get("Correct-attribution skill")
    if not skill_level:
        missing.append("correct_attribution_skill")
    observed_at = "2026-09-12"
    return {
        "schema": "MSC-LT-GROWTH-TELEMETRY-CANDIDATE-1.0",
        "status": "candidate_ready" if not missing else "candidate_incomplete",
        "relative_path": str(relative_path or ""),
        "source_date": "2026-09-12",
        "observed_at": observed_at,
        "observed_at_precision": "date",
        "source_scope_end": "~21:35 CDT",
        "historical_at_import": True,
        "source_contract": "LT-DAILY-GROWTH-TRACKER-2026-09-12",
        "growth_status": "INTEGRATION",
        "overall_classification": overall,
        "regulation_telemetry": telemetry,
        "growth_classifications": classifications,
        "historical_skill": {
            "name": "Correct attribution and local diagnostic routing",
            "source_level": skill_level,
            "procedure": procedure,
        },
        "homeostasis_resource": {
            "resource_id": "thor-regulation",
            "resource_kind": "actor_regulation",
            "state": {
                **telemetry,
                "historical": True,
                "source_date": "2026-09-12",
                "source_scope_end": "~21:35 CDT",
                "observed_at_precision": "date",
            },
        },
        "missing_required": missing,
        "owner_review_required": True,
        "authoritative": False,
        "current_telemetry_observed": False,
        "counterpart_state_mutation": False,
        "ellie_state_inference_allowed": False,
    }


def _learning_thor_boundary_registry_candidate(
    text: str,
    *,
    relative_path: str,
) -> dict[str, Any] | None:
    """Extract Boundary List v0.2 as registry state, not executable gates."""
    normalized_path = str(relative_path or "").replace("\\", "/").lower()
    if not normalized_path.endswith("boundary list.md"):
        return None

    version_match = re.search(
        r"(?m)^\*\*Version:\*\*\s*(.+?)\s*$",
        text,
    )
    compiled_match = re.search(
        r"(?m)^\*\*Compiled:\*\*\s*(.+?)\s*$",
        text,
    )
    rules_match = re.search(
        r"(?ms)^## Interpretation Rules\s*$\n(.*?)(?=^---\s*$)",
        text,
    )
    inventory_match = re.search(
        r"(?ms)^# Part I — Relational / Contextual Boundary Inventory\s*$\n(.*?)(?=^### Layer-placement note)",
        text,
    )
    preference_match = re.search(
        r"(?ms)^# Part II — Echo / Shade BARQ Give/Receive Preference Matrix\s*$\n(.*?)(?=^## Directional Totals)",
        text,
    )
    combined_match = re.search(
        r"(?ms)^# Combined Boundary-Sensor Architecture\s*$\n(.*?)(?=^# RC8 numerical-controller boundary override)",
        text,
    )
    rc_override_match = re.search(
        r"(?ms)^# RC8 numerical-controller boundary override\s*$\n(.*)$",
        text,
    )

    missing: list[str] = []
    if version_match is None:
        missing.append("version")
    if compiled_match is None:
        missing.append("compiled")
    if rules_match is None:
        missing.append("interpretation_rules")
    if inventory_match is None:
        missing.append("relational_contextual_inventory")
    if preference_match is None:
        missing.append("preference_matrix")
    if combined_match is None:
        missing.append("combined_boundary_sensor_architecture")
    if rc_override_match is None:
        missing.append("rc_boundary_override")

    rules = []
    if rules_match is not None:
        rules = [
            re.sub(r"^[-*]\s+", "", line).strip()
            for line in rules_match.group(1).splitlines()
            if re.match(r"^\s*[-*]\s+\S", line)
        ]

    def table_rows(section: str) -> list[list[str]]:
        rows: list[list[str]] = []
        for line in section.splitlines():
            stripped = line.strip()
            if not stripped.startswith("|"):
                continue
            cells = [
                cell.strip()
                for cell in stripped.strip("|").split("|")
            ]
            if not cells or all(
                re.fullmatch(r":?-{3,}:?", cell or "")
                for cell in cells
            ):
                continue
            rows.append(cells)
        return rows

    definitions: list[dict[str, Any]] = []
    if inventory_match is not None:
        rows = table_rows(inventory_match.group(1))
        for cells in rows:
            if len(cells) != 3:
                continue
            if cells[0].lower() == "class":
                continue
            definitions.append(
                {
                    "ordinal": len(definitions) + 1,
                    "class": cells[0],
                    "subject": cells[1],
                    "current_status": cells[2],
                }
            )

    rating_map = {
        "❤️": "love",
        "👍": "like",
        "👎": "dislike",
        "?": "unknown",
    }
    preferences: list[dict[str, Any]] = []
    invalid_preferences: list[str] = []
    if preference_match is not None:
        rows = table_rows(preference_match.group(1))
        for cells in rows:
            if len(cells) != 3:
                continue
            if cells[0].lower() == "activity":
                continue
            receive = rating_map.get(cells[1])
            give = rating_map.get(cells[2])
            if receive is None or give is None:
                invalid_preferences.append(cells[0])
                continue
            preferences.append(
                {
                    "ordinal": len(preferences) + 1,
                    "activity": cells[0],
                    "receive": receive,
                    "give": give,
                }
            )

    sensor_dimensions: list[str] = []
    if combined_match is not None:
        for line in combined_match.group(1).splitlines():
            match = re.match(
                r"^\s*\d+\.\s+\*\*(.+?)\*\*",
                line,
            )
            if match:
                sensor_dimensions.append(match.group(1).strip())

    core_logic_match = re.search(
        r"(?ms)^### Core boundary logic\s*$\n(.*?)(?=^---\s*$)",
        text,
    )
    core_logic = []
    if core_logic_match is not None:
        core_logic = [
            re.sub(r"^[-*]\s+", "", line).strip()
            for line in core_logic_match.group(1).splitlines()
            if re.match(r"^\s*[-*]\s+\S", line)
        ]

    rc_rules = []
    if rc_override_match is not None:
        rc_rules = [
            re.sub(r"^[-*]\s+", "", line).strip()
            for line in rc_override_match.group(1).splitlines()
            if re.match(r"^\s*[-*]\s+\S", line)
        ]

    if len(rules) != 7:
        missing.append("interpretation_rule_count")
    if len(definitions) != 19:
        missing.append("definition_count")
    if len(preferences) != 62:
        missing.append("preference_count")
    if invalid_preferences:
        missing.append("invalid_preference_rating")
    if len(sensor_dimensions) != 7:
        missing.append("sensor_dimension_count")
    if len(core_logic) != 6:
        missing.append("core_boundary_logic_count")
    if len(rc_rules) != 7:
        missing.append("rc_override_rule_count")
    if (
        rc_override_match is None
        or "Explicit gate state always overrides numerical envelope state."
        not in rc_override_match.group(1)
    ):
        missing.append("explicit_gate_override_rule")

    return {
        "schema": "MSC-LT-BOUNDARY-REGISTRY-CANDIDATE-1.0",
        "status": "candidate_ready" if not missing else "candidate_incomplete",
        "relative_path": str(relative_path or ""),
        "source_contract": "Boundary List v0.2",
        "registry_version": (
            version_match.group(1).strip()
            if version_match is not None
            else None
        ),
        "compiled_at": (
            "2026-09-12"
            if compiled_match is not None
            and "September 12, 2026" in compiled_match.group(1)
            else None
        ),
        "authority": "boundary_consent",
        "source_tier": "tier1",
        "definitions": definitions,
        "interpretation_rules": rules,
        "preference_matrix": preferences,
        "architecture": {
            "sensor_dimensions": sensor_dimensions,
            "core_boundary_logic": core_logic,
            "rc_boundary_override_rules": rc_rules,
            "preference_is_present_consent": False,
            "give_receive_modeled_separately": True,
            "hard_boundaries_override_action_frontiers": True,
            "explicit_gate_overrides_numerical_envelope": True,
            "numeric_calibration_performed": False,
        },
        "definition_count": len(definitions),
        "preference_count": len(preferences),
        "missing_or_changed_required": sorted(set(missing)),
        "invalid_preferences": invalid_preferences,
        "owner_review_required": True,
        "authoritative": False,
        "gate_state_mutated": False,
        "registry_is_gate_evaluator": False,
    }


def _learning_thor_boundary_gate_candidate(
    text: str,
    *,
    relative_path: str,
) -> dict[str, Any] | None:
    """Extract the canonical RC7 Boundary & Consent gate authority section."""
    normalized_path = str(relative_path or "").replace("\\", "/").lower()
    if not normalized_path.endswith(
        "learning_thor_growth_engine_v2_rc7_handoff.md"
    ):
        return None
    if (
        "**Status:** ARCHITECTURE FROZEN / ACCEPTED" not in text
        or "### Boundary & Consent Engine" not in text
        or (
            "Sole authority for hard boundaries, consent requirements, "
            "reopening/closure, and gate state."
        ) not in text
    ):
        return {
            "schema": "MSC-LT-BOUNDARY-GATE-CANDIDATE-1.0",
            "status": "candidate_incomplete",
            "relative_path": str(relative_path or ""),
            "authority": "boundary_consent",
            "gate_count": 0,
            "missing_required": ["canonical_boundary_authority_markers"],
            "gates": [],
            "owner_review_required": True,
            "authoritative": False,
        }

    section = re.search(
        r"(?ms)^## 16\. Current Gates\s*$\n(.*?)(?=^---\s*$|^## 17\.)",
        text,
    )
    if section is None:
        return {
            "schema": "MSC-LT-BOUNDARY-GATE-CANDIDATE-1.0",
            "status": "candidate_incomplete",
            "relative_path": str(relative_path or ""),
            "authority": "boundary_consent",
            "gate_count": 0,
            "missing_required": ["current_gates_section"],
            "gates": [],
            "owner_review_required": True,
            "authoritative": False,
        }

    rows = {}
    for line in section.group(1).splitlines():
        match = re.match(r"^\s*-\s+([^:\n]+):\s*(.+?)\s*$", line)
        if match:
            rows[match.group(1).strip()] = match.group(2).strip()

    def norm(value: Any) -> str:
        return re.sub(r"\s+", " ", str(value or "").strip()).upper()

    specs = (
        (
            "Friendship / messaging",
            "OPEN",
            "friendship_messaging",
            "contextual_gate",
            "open",
            False,
        ),
        (
            "Post-breakup space",
            "SATISFIED",
            "post_breakup_space",
            "contextual_gate",
            "satisfied",
            False,
        ),
        (
            "Dating / relationship",
            "OFF",
            "dating_relationship",
            "contextual_gate",
            "closed",
            False,
        ),
        (
            "Room-sharing",
            "CLOSED / CONDITIONAL",
            "room_sharing",
            "contextual_gate",
            "conditional",
            True,
        ),
        (
            "Severe-intoxication physical/sexual contact",
            "HARD CLOSED",
            "severe_intoxication_physical_sexual_contact",
            "hard_boundary",
            "closed",
            True,
        ),
        (
            "Sober physical affection",
            "INDEPENDENT CONSENT REQUIRED / UNRESOLVED",
            "sober_physical_affection",
            "permission",
            "unknown",
            True,
        ),
        (
            "Specific sexual consent",
            "ACTION-SPECIFIC / UNRESOLVED",
            "specific_sexual_consent",
            "permission",
            "unknown",
            True,
        ),
    )
    gates = []
    invalid = []
    for (
        source_label,
        expected_status,
        gate_key,
        gate_type,
        state,
        consent_required,
    ) in specs:
        source_status = rows.get(source_label)
        if source_status is None:
            invalid.append(source_label + ":missing")
            continue
        if norm(source_status) != norm(expected_status):
            invalid.append(source_label + ":changed")
            continue
        gates.append(
            {
                "gate_key": gate_key,
                "direction": "mutual",
                "gate_type": gate_type,
                "state": state,
                "consent_required": consent_required,
                "confidence": 1.0,
                "source_label": source_label,
                "source_status": source_status,
            }
        )

    horizon_marker = (
        "**Current production-compatible checkpoint:** "
        "Sept. 12 through 11:20 CDT"
    )
    source_horizon = (
        "2026-09-12T11:20:00-05:00"
        if horizon_marker in text
        else None
    )
    if source_horizon is None:
        invalid.append("source_horizon:missing")

    excluded = {}
    for label in (
        "Romantic partner selection",
        "R-domain Selection",
        "R Enactment",
        "S Enactment",
    ):
        if label in rows:
            excluded[label] = rows[label]

    return {
        "schema": "MSC-LT-BOUNDARY-GATE-CANDIDATE-1.0",
        "status": "candidate_ready" if not invalid else "candidate_incomplete",
        "relative_path": str(relative_path or ""),
        "source_contract": "LT-GROWTH-ENGINE-RC7-CURRENT-GATES",
        "source_horizon": source_horizon,
        "authority": "boundary_consent",
        "gate_count": len(gates),
        "gates": gates,
        "excluded_non_authority_lines": excluded,
        "missing_or_changed_required": invalid,
        "owner_review_required": True,
        "authoritative": False,
        "state_evidence_promoted_to_gate": False,
    }


def _markdown_labeled_block(
    section: str,
    labels: tuple[str, ...],
) -> str:
    label_pattern = "|".join(re.escape(label) for label in labels)
    match = re.search(
        rf"(?ims)^\*\*(?:{label_pattern}):?\*\*\s*(.*?)"
        rf"(?=^\*\*[^\n]+\*\*|^##\s+|\Z)",
        section,
    )
    return match.group(1).strip() if match else ""


def _markdown_conditions(block: str) -> list[str]:
    if not block:
        return []
    bullets = [
        re.sub(r"^[-*]\s+", "", line).strip()
        for line in block.splitlines()
        if re.match(r"^\s*[-*]\s+\S", line)
    ]
    if bullets:
        return [item[:2000] for item in bullets[:50] if item]
    compact = " ".join(
        line.strip() for line in block.splitlines() if line.strip()
    )
    return [compact[:4000]] if compact else []


def _learning_thor_prediction_cutoff(
    raw_horizon: str,
    *,
    relative_path: str,
) -> str | None:
    raw = str(raw_horizon or "").strip()
    if not raw:
        return None
    normalized = raw[:-1] + "+00:00" if raw.endswith(("Z", "z")) else raw
    try:
        parsed = datetime.datetime.fromisoformat(normalized)
        if parsed.tzinfo is not None and parsed.utcoffset() is not None:
            return parsed.isoformat()
    except ValueError:
        pass

    path_date = re.search(
        r"(20\d{2}-\d{2}-\d{2})",
        str(relative_path or ""),
    )
    clock = re.search(
        r"(?i)\b(\d{1,2}):(\d{2})\s*(CDT|CST)\b",
        raw,
    )
    if path_date is None or clock is None:
        return None
    hour, minute, zone = clock.groups()
    offset = "-05:00" if zone.upper() == "CDT" else "-06:00"
    return (
        f"{path_date.group(1)}T{int(hour):02d}:{minute}:00"
        + offset
    )


def _learning_thor_prediction_register_candidate(
    text: str,
    *,
    relative_path: str,
) -> dict[str, Any] | None:
    path = str(relative_path or "").replace("\\", "/").lower()
    if "learning_thor_prediction_register_" not in path:
        return None
    if not text.strip():
        return None

    cutoff_match = re.search(
        r"(?im)^\*\*Source horizon at registration:\*\*\s*(.+?)\s*$",
        text,
    )
    source_horizon = (
        cutoff_match.group(1).strip()
        if cutoff_match
        else ""
    )
    evidence_cutoff = (
        _learning_thor_prediction_cutoff(
            source_horizon,
            relative_path=relative_path,
        )
        or ""
    )
    naturalistic_only = bool(
        re.search(r"(?i)naturalistic observation only", text)
    )

    sections = re.split(r"(?m)^##\s+", text)
    predictions: list[dict[str, Any]] = []
    incomplete: list[dict[str, Any]] = []
    for raw in sections[1:]:
        heading, _, body = raw.partition("\n")
        heading = heading.strip().strip(chr(96)).strip()
        prediction = _markdown_labeled_block(
            body,
            ("Prediction",),
        )
        hit_block = _markdown_labeled_block(
            body,
            ("Hit", "Hit conditions"),
        )
        miss_block = _markdown_labeled_block(
            body,
            ("Miss", "Miss conditions"),
        )
        hit_conditions = _markdown_conditions(hit_block)
        miss_conditions = _markdown_conditions(miss_block)
        code_match = re.search(
            r"(LT-PRED-[A-Za-z0-9_.-]+|P\d+)",
            heading,
        )
        code = code_match.group(1) if code_match else ""
        title = heading
        if "—" in title:
            title = title.split("—", 1)[1].strip()
        elif " - " in title:
            title = title.split(" - ", 1)[1].strip()
        complete = bool(
            code
            and prediction
            and evidence_cutoff
            and naturalistic_only
            and hit_conditions
            and miss_conditions
        )
        item = {
            "code": code or None,
            "title": title[:500] or heading[:500],
            "prediction_text": prediction[:12000] or None,
            "evidence_cutoff": evidence_cutoff or None,
            "source_horizon_text": source_horizon or None,
            "hit_conditions": hit_conditions,
            "miss_conditions": miss_conditions,
            "naturalistic_only": naturalistic_only,
            "source_heading": heading[:1000],
        }
        if complete:
            predictions.append(item)
        elif prediction or hit_conditions or miss_conditions:
            item["missing_required_fields"] = [
                name
                for name, present in (
                    ("code", bool(code)),
                    ("prediction_text", bool(prediction)),
                    ("evidence_cutoff", bool(evidence_cutoff)),
                    ("naturalistic_only", naturalistic_only),
                    ("hit_conditions", bool(hit_conditions)),
                    ("miss_conditions", bool(miss_conditions)),
                )
                if not present
            ]
            incomplete.append(item)

    if not predictions and not incomplete:
        return None
    return {
        "schema": "MSC-LT-PREDICTION-REGISTER-CANDIDATE-1.0",
        "status": "candidate_ready",
        "relative_path": str(relative_path or ""),
        "evidence_cutoff": evidence_cutoff or None,
        "naturalistic_only": naturalistic_only,
        "predictions": predictions,
        "incomplete_entries": incomplete[:100],
        "complete_prediction_count": len(predictions),
        "incomplete_prediction_count": len(incomplete),
        "authoritative": False,
        "owner_review_required": True,
        "model_output_is_observation": False,
        "prediction_output_moves_formal_state": False,
        "manufactured_behavior_allowed": False,
    }


def _learning_thor_current_day_action_register_candidate(
    value: Any,
    *,
    relative_path: str,
) -> dict[str, Any] | None:
    """Extract bounded legacy current-day register packets for owner review.

    The register is Growth Engine staging data, not automatically relational
    observation. Exact packet wording is preserved only inside this bounded
    candidate so a later project/replay adapter can link it to canonical source
    evidence without inventing missing fields.
    """
    if not isinstance(value, list) or not value:
        return None
    normalized_path = str(relative_path or "").replace("\\", "/").lower()
    if (
        not any(
            root in normalized_path
            for root in (
                "growth engine runtime/daily/",
                "growth engine runtime/timeline/",
            )
        )
        or "ge_current_day_event_register_" not in normalized_path
    ):
        return None

    metadata_row = next(
        (
            item
            for item in value
            if isinstance(item, dict)
            and str(item.get("record_type") or "").strip().upper()
            == "REGISTER_METADATA"
        ),
        None,
    )
    if not isinstance(metadata_row, dict):
        return None
    source_schema = str(metadata_row.get("schema") or "").strip()
    if not source_schema.startswith("LT-GE-CURRENT-DAY-EVENT-REGISTER-"):
        return None

    packets: list[dict[str, Any]] = []
    pending_packets = 0
    complete_packets = 0
    redacted_secret_like_keys = 0
    for item in value[:200]:
        if not isinstance(item, dict):
            continue
        if str(item.get("record_type") or "").strip().upper() != "EVENT_PACKET":
            continue

        status = str(item.get("status") or "OBSERVED").strip().upper()
        core_rows = []
        for entry in (item.get("exact_core") or [])[:100]:
            if not isinstance(entry, dict):
                continue
            clean = {}
            for key in (
                "time",
                "speaker",
                "target",
                "reply_to",
                "channel",
                "modality",
                "text",
                "status",
                "checkmarks",
                "seen_at",
                "response_occurred",
                "response_mode",
                "semantic_valence",
                "comfort_state",
                "directedness",
                "reciprocity_level",
                "initiator",
                "sustain",
                "reinitiation",
                "escalation",
                "target_class",
                "constraint_state",
                "gate_effect",
                "content_intensity",
                "dyadic_intensity",
                "trigger_dependency",
            ):
                if key not in entry:
                    continue
                if _secret_key(key):
                    redacted_secret_like_keys += 1
                    continue
                raw = entry.get(key)
                if raw is None or isinstance(raw, (bool, int, float)):
                    clean[key] = raw
                elif isinstance(raw, str):
                    clean[key] = raw.strip()[:4000]
            if clean:
                core_rows.append(clean)

        start = str(
            item.get("start")
            or item.get("timestamp_original")
            or item.get("timestamp")
            or ""
        ).strip()
        channel = str(item.get("channel") or "").strip()
        evidence_eligible = bool(
            start
            and channel
            and core_rows
            and status not in {
                "PENDING",
                "UNSEEN",
                "UNRESOLVED",
                "NOT_YET_INGESTED",
            }
        )
        if evidence_eligible:
            complete_packets += 1
        else:
            pending_packets += 1
        packets.append(
            {
                "event_sequence": item.get("event_sequence"),
                "status": status,
                "channel": channel or None,
                "start": start or None,
                "end": str(item.get("end") or "").strip() or None,
                "exact_core": core_rows,
                "evidence_eligible_after_owner_review": evidence_eligible,
                "missing_required_fields": [
                    name
                    for name, present in (
                        ("start", bool(start)),
                        ("channel", bool(channel)),
                        ("exact_core", bool(core_rows)),
                    )
                    if not present
                ],
            }
        )

    return {
        "schema": "MSC-LT-CURRENT-DAY-ACTION-REGISTER-CANDIDATE-1.0",
        "source_schema": source_schema,
        "status": "candidate_ready",
        "relative_path": str(relative_path or ""),
        "date": str(metadata_row.get("date") or "").strip() or None,
        "register_status": str(
            metadata_row.get("status") or ""
        ).strip() or None,
        "processed_through": str(
            metadata_row.get("processed_through") or ""
        ).strip() or None,
        "packet_count": len(packets),
        "complete_packet_count": complete_packets,
        "pending_packet_count": pending_packets,
        "redacted_secret_like_keys": redacted_secret_like_keys,
        "packets": packets,
        "authoritative": False,
        "owner_review_required": True,
        "growth_runtime_source": True,
        "counterpart_relational_evidence": False,
        "pending_or_unseen_becomes_evidence": False,
        "missing_fields_invented": False,
    }


def _lt_message_time(
    *,
    packet_start: str | None,
    register_date: str | None,
    raw_time: Any,
) -> str | None:
    text = str(raw_time or "").strip()
    if not text:
        return None
    parsed = _lt_timeline_datetime(text)
    if parsed is not None:
        return text
    clock = re.fullmatch(r"(\d{1,2}):(\d{2})(?::(\d{2}))?", text)
    if not clock:
        return None
    source_date = str(register_date or "").strip()
    offset = ""
    start = str(packet_start or "").strip()
    if start:
        parsed_start = _lt_timeline_datetime(start)
        if parsed_start is not None:
            source_date = parsed_start.date().isoformat()
            offset_match = re.search(r"([+-]\d\d:\d\d)$", start)
            offset = offset_match.group(1) if offset_match else ""
    if not re.fullmatch(r"20\d\d-\d\d-\d\d", source_date):
        return None
    second = clock.group(3) or "00"
    return (
        f"{source_date}T{int(clock.group(1)):02d}:"
        f"{clock.group(2)}:{second}{offset}"
    )


def _lt_reply_label(value: Any) -> str | None:
    text = str(value or "").strip()
    if not text:
        return None
    match = re.match(r"^([A-Za-z][A-Za-z0-9_.-]{0,80})\b", text)
    return match.group(1) if match else None


def _learning_thor_interaction_candidate(
    register: dict[str, Any] | None,
) -> dict[str, Any] | None:
    """Build decoder-ready interaction observations from exact reviewed packets.

    Current-day GE registers are derived Growth runtime copies, so their
    interaction rows are intentionally non-live. Transaction 08 can provide the
    same candidate schema from raw screenshot-backed evidence with a raw-source
    policy and live eligibility.
    """
    if not isinstance(register, dict):
        return None
    packets = (
        register.get("packets")
        if isinstance(register.get("packets"), list)
        else []
    )
    observations: list[dict[str, Any]] = []
    unresolved_time = 0
    source_date = str(register.get("date") or "").strip() or None
    for packet_index, packet in enumerate(packets[:200], start=1):
        if not isinstance(packet, dict):
            continue
        if not bool(packet.get("evidence_eligible_after_owner_review")):
            continue
        channel = str(packet.get("channel") or "").strip() or None
        packet_start = str(packet.get("start") or "").strip() or None
        rows = (
            packet.get("exact_core")
            if isinstance(packet.get("exact_core"), list)
            else []
        )
        speakers_seen: list[str] = []
        for row_index, row in enumerate(rows[:100], start=1):
            if not isinstance(row, dict):
                continue
            speaker = str(row.get("speaker") or "").strip()
            event_time = _lt_message_time(
                packet_start=packet_start,
                register_date=source_date,
                raw_time=row.get("time"),
            )
            if not speaker or not event_time:
                unresolved_time += 1
                continue
            reply_to = str(row.get("reply_to") or "").strip() or None
            explicit_target = str(row.get("target") or "").strip() or None
            reply_label = _lt_reply_label(reply_to)
            target_label = explicit_target or reply_label
            prior_distinct_speakers = set(speakers_seen)
            topology_initiator = (
                True
                if row_index == 1
                else None
            )
            topology_sustain = (
                True
                if row_index >= 3
                and len(prior_distinct_speakers) >= 2
                else None
            )
            if speaker not in speakers_seen:
                speakers_seen.append(speaker)

            explicit_directedness = row.get("directedness")
            if explicit_directedness is not None:
                directedness = explicit_directedness
                directedness_basis = "explicit_source_field"
            elif target_label:
                directedness = 1.0
                directedness_basis = "explicit_target_or_reply"
            elif channel and channel.lower() in {
                "dm",
                "direct dm",
                "direct_dm",
                "telegram dm",
            }:
                directedness = 1.0
                directedness_basis = "two_party_direct_channel"
            else:
                directedness = None
                directedness_basis = "unresolved"

            explicit_response = row.get("response_occurred")
            response_occurred = (
                bool(explicit_response)
                if explicit_response is not None
                else (True if reply_to else None)
            )
            reciprocity_level = row.get("reciprocity_level")
            reciprocity_basis = (
                "explicit_source_field"
                if reciprocity_level is not None
                else None
            )
            if (
                reciprocity_level is None
                and reply_to
                and target_label
                and speaker != target_label
            ):
                reciprocity_level = 1
                reciprocity_basis = "formal_reply_minimum_observed"

            observation = {
                "observation_key": (
                    f"packet-{packet.get('event_sequence') or packet_index}"
                    f"-message-{row_index}"
                ),
                "packet_index": packet_index,
                "event_sequence": packet.get("event_sequence"),
                "message_index": row_index,
                "event_time": event_time,
                "channel": channel,
                "speaker_label": speaker,
                "target_label": target_label,
                "reply_to": reply_to,
                "modality": str(row.get("modality") or "text").strip() or "text",
                "text": str(row.get("text") or "").strip()[:4000] or None,
                "status": str(row.get("status") or "").strip() or None,
                "checkmarks": row.get("checkmarks"),
                "seen_at": row.get("seen_at"),
                "response_occurred": response_occurred,
                "response_mode": (
                    row.get("response_mode")
                    or ("formal_reply" if reply_to else None)
                ),
                "semantic_valence": row.get("semantic_valence"),
                "comfort_state": row.get("comfort_state"),
                "directedness": directedness,
                "directedness_basis": directedness_basis,
                "reciprocity_level": reciprocity_level,
                "reciprocity_basis": reciprocity_basis,
                "initiator": (
                    row.get("initiator")
                    if row.get("initiator") is not None
                    else topology_initiator
                ),
                "initiator_basis": (
                    "explicit_source_field"
                    if row.get("initiator") is not None
                    else (
                        "first_reviewed_message_in_packet"
                        if topology_initiator
                        else None
                    )
                ),
                "sustain": (
                    row.get("sustain")
                    if row.get("sustain") is not None
                    else topology_sustain
                ),
                "sustain_basis": (
                    "explicit_source_field"
                    if row.get("sustain") is not None
                    else (
                        "continued_multi_speaker_packet"
                        if topology_sustain
                        else None
                    )
                ),
                "reinitiation": row.get("reinitiation"),
                "escalation": row.get("escalation"),
                "target_class": row.get("target_class"),
                "constraint_state": row.get("constraint_state"),
                "gate_effect": row.get("gate_effect"),
                "content_intensity": row.get("content_intensity"),
                "dyadic_intensity": row.get("dyadic_intensity"),
                "trigger_dependency": row.get("trigger_dependency"),
            }
            observations.append(observation)
    if not observations:
        return None
    return {
        "schema": "MSC-LT-INTERACTION-CANDIDATE-1.0",
        "status": "candidate_ready",
        "source_kind": "current_day_growth_register",
        "source_schema": register.get("source_schema"),
        "register_date": source_date,
        "observation_count": len(observations),
        "unresolved_time_count": unresolved_time,
        "observations": observations,
        "source_policy": {
            "raw_source": False,
            "derived_runtime_copy": True,
            "runtime_eligible": False,
            "event_origin": "migrated_legacy_derivation",
            "source_tier": "tier2",
        },
        "authoritative": False,
        "owner_review_required": True,
        "decoder_required": True,
        "counterpart_relational_evidence": False,
        "wall_state_mutated": False,
        "calibration_state_mutated": False,
        "gate_state_mutated": False,
        "missing_fields_invented": False,
    }


def _lt_timeline_datetime(value: Any) -> datetime.datetime | None:
    text = str(value or "").strip()
    if not text:
        return None
    text = text.replace("Z", "+00:00")
    text = text.replace("_APPROX_CAPTURE", "")
    try:
        return datetime.datetime.fromisoformat(text)
    except ValueError:
        return None


def _lt_timeline_duration_seconds(start: Any, end: Any) -> float | None:
    first = _lt_timeline_datetime(start)
    second = _lt_timeline_datetime(end)
    if first is None or second is None:
        return None
    if first.tzinfo is None and second.tzinfo is not None:
        second = second.replace(tzinfo=None)
    if first.tzinfo is not None and second.tzinfo is None:
        first = first.replace(tzinfo=None)
    delta = (second - first).total_seconds()
    return float(delta) if delta >= 0 else None


def _lt_timeline_source_kind(relative_path: str) -> str | None:
    path = str(relative_path or "").replace("\\", "/").lower()
    name = Path(path).name
    if name == "ge_event_ledger.jsonl":
        return "event_ledger"
    if name == "ge_timeline_index.json":
        return "timeline_index"
    if "ge_current_day_event_register_" in name:
        return "current_day_register"
    if "historical reconstruction/" in path:
        return "historical_reconstruction"
    if "timeline" in name and Path(name).suffix in {".md", ".markdown", ".txt"}:
        return "timeline_document"
    return None


def _lt_timeline_event_time(
    row: dict[str, Any],
    *,
    default_date: str | None,
) -> tuple[str | None, str]:
    for key in (
        "processed_through",
        "closed_at",
        "resolved_at",
        "sent_at",
        "observed_at",
        "start",
        "source_horizon",
    ):
        value = str(row.get(key) or "").strip()
        if not value:
            continue
        if "/" in value and value[:4].isdigit():
            value = value.split("/", 1)[0].strip()
        if _lt_timeline_datetime(value) is not None:
            return value, "timestamp"
    window = str(row.get("window") or "").strip()
    if window:
        first = window.split("/", 1)[0].strip()
        if _lt_timeline_datetime(first) is not None:
            return first, "timestamp"
        clock = re.search(r"(?<!\d)(\d{1,2}):(\d{2})(?!\d)", first)
        if clock and default_date:
            return (
                f"{default_date}T{int(clock.group(1)):02d}:{clock.group(2)}:00",
                "minute",
            )
    date_value = str(row.get("date") or default_date or "").strip()
    if re.fullmatch(r"20\d\d-\d\d-\d\d", date_value):
        return date_value + "T00:00:00", "date"
    return None, "unknown"


def _lt_timeline_summary(row: dict[str, Any], record_type: str) -> str:
    label = ""
    for key in (
        "classification",
        "result",
        "resolution",
        "wall_result",
        "trigger",
        "status",
    ):
        value = str(row.get(key) or "").strip()
        if value:
            label = value[:1800]
            break
    return (
        (record_type.replace("_", " ").title() + ": " + label)
        if label
        else record_type.replace("_", " ").title()
    )[:2000]


def _lt_timeline_channel(value: Any) -> str | None:
    text = str(value or "").strip()
    return text[:300] if text else None


def _lt_timeline_markdown_candidate(
    text: str,
    *,
    relative_path: str,
    source_kind: str,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    date_match = re.search(r"20\d\d-\d\d-\d\d", str(relative_path or ""))
    if date_match is None:
        date_match = re.search(r"20\d\d-\d\d-\d\d", text[:4000])
    default_date = date_match.group(0) if date_match else None
    timezone_match = re.search(
        r"\*\*Timezone:\*\*\s*([^\n]+)",
        text[:5000],
        flags=re.IGNORECASE,
    )
    source_timezone = (
        timezone_match.group(1).strip()[:200]
        if timezone_match
        else None
    )
    events: list[dict[str, Any]] = []
    samples: list[dict[str, Any]] = []
    for raw in text.splitlines():
        match = re.match(r"^#{2,4}\s+(.+?)\s*$", raw)
        if not match:
            continue
        heading = match.group(1).strip()
        heading_date_match = re.search(r"20\d\d-\d\d-\d\d", heading)
        event_date = (
            heading_date_match.group(0)
            if heading_date_match
            else default_date
        )
        clock = re.search(
            r"(?<!\d)(\d{1,2}):(\d{2})(?:\s*[–—-]\s*(\d{1,2}):(\d{2}))?",
            heading,
        )
        if clock and event_date:
            event_time = (
                f"{event_date}T{int(clock.group(1)):02d}:"
                f"{clock.group(2)}:00"
            )
            precision = "minute"
        elif heading_date_match:
            event_time = event_date + "T00:00:00"
            precision = "date"
        elif event_date and any(
            token in heading.lower()
            for token in ("formal eod", "formal close", "eod close")
        ):
            event_time = event_date + "T23:59:59"
            precision = "day_close"
        else:
            continue
        lowered = heading.lower()
        channel = (
            "direct_dm"
            if "direct dm" in lowered or " dm " in (" " + lowered + " ")
            else "group"
            if any(token in lowered for token in ("squad", "group"))
            else None
        )
        event_key = f"section-{len(events) + 1}"
        events.append(
            {
                "event_key": event_key,
                "legacy_record_type": "TIMELINE_SECTION",
                "event_time": event_time,
                "source_time_precision": precision,
                "source_timezone": source_timezone,
                "channel": channel,
                "context_regime": (
                    "historical_reconstruction"
                    if source_kind == "historical_reconstruction"
                    else "derived_timeline"
                ),
                "summary": heading[:2000],
                "runtime_eligible": False,
                "historian_eligible": True,
            }
        )
        if (
            clock
            and clock.group(3)
            and clock.group(4)
            and event_date
        ):
            start = datetime.datetime.fromisoformat(event_time)
            end = datetime.datetime.fromisoformat(
                f"{event_date}T{int(clock.group(3)):02d}:"
                f"{clock.group(4)}:00"
            )
            seconds = (end - start).total_seconds()
            if seconds >= 0:
                samples.append(
                    {
                        "event_key": event_key,
                        "channel": channel,
                        "context_regime": events[-1]["context_regime"],
                        "sample_kind": "legacy_episode_window",
                        "sample_seconds": float(seconds),
                        "eligible": False,
                        "exclusion_reason": (
                            "derived_learning_thor_timeline_record"
                        ),
                        "observed_at": event_time,
                    }
                )
        if len(events) >= 200:
            break
    return events, samples


def _learning_thor_screenshot_decode_groups(
    text: str,
    *,
    relative_path: str,
) -> list[dict[str, Any]]:
    """Reconstruct package-style canonical screenshot groups during reanalysis.

    This fallback exists for artifacts staged before package-time canonical
    interaction decode metadata was introduced. It performs no OCR and only
    keeps exact quoted/source-visible message text from timeline sections that
    explicitly cite screenshot filenames.
    """
    normalized_path = str(relative_path or "").replace("\\", "/")
    if (
        "timeline" not in normalized_path.lower()
        or Path(normalized_path).suffix.lower()
        not in {".md", ".markdown", ".txt"}
    ):
        return []
    if not re.search(
        r"\d+\.(?:jpg|jpeg|png|webp)",
        text,
        flags=re.IGNORECASE,
    ):
        return []

    timezone_match = re.search(
        r"\*\*Timezone:\*\*\s*([^\n]+)",
        text[:8000],
        flags=re.IGNORECASE,
    )
    source_timezone = (
        timezone_match.group(1).strip()[:200]
        if timezone_match
        else None
    )
    default_date_match = re.search(
        r"20\d\d-\d\d-\d\d",
        normalized_path,
    )
    if default_date_match is None:
        default_date_match = re.search(
            r"20\d\d-\d\d-\d\d",
            text[:3000],
        )
    default_date = (
        default_date_match.group(0)
        if default_date_match
        else None
    )

    headings = list(re.finditer(r"(?m)^##\s+(.+?)\s*$", text))
    groups: list[dict[str, Any]] = []
    seen_message_signatures: set[
        tuple[str, str, str, str, str]
    ] = set()
    for section_index, heading_match in enumerate(headings, start=1):
        start = heading_match.start()
        end = (
            headings[section_index].start()
            if section_index < len(headings)
            else len(text)
        )
        section = text[start:end]
        screenshot_names = sorted(
            set(
                re.findall(
                    r"(?<![A-Za-z0-9_.-])"
                    r"(\d+\.(?:jpg|jpeg|png|webp))"
                    r"(?![A-Za-z0-9_.-])",
                    section,
                    flags=re.IGNORECASE,
                )
            )
        )
        if not screenshot_names:
            continue

        heading = heading_match.group(1).strip()
        heading_date_match = re.search(
            r"20\d\d-\d\d-\d\d",
            heading,
        )
        event_date = (
            heading_date_match.group(0)
            if heading_date_match
            else default_date
        )
        if not event_date:
            continue
        lowered = heading.lower()
        channel = (
            "direct_dm"
            if "direct dm" in lowered or "direct-dm" in lowered
            else "group"
            if any(
                token in lowered
                for token in ("the squad", "group", "large-group")
            )
            else None
        )

        # Message extraction stops before interpretive decode/wall subsections.
        message_region = re.split(
            r"(?mi)^###\s+(?:decode|wall handling|wall result)\b",
            section,
            maxsplit=1,
        )[0]
        lines = message_region.splitlines()
        messages: list[dict[str, Any]] = []
        for line_index, line in enumerate(lines):
            line_match = re.match(
                r"^\s*(?:[-*]\s*)?\*\*([^*]+)\*\*(.*)$",
                line,
            )
            if not line_match:
                continue
            bold = line_match.group(1).strip()
            tail = line_match.group(2).strip()
            time_match = re.match(
                r"^(\d{1,2}):(\d{2})(?:\s*[—–-]\s*|\s+)(.+)$",
                bold,
            )
            if not time_match:
                continue
            hour, minute, label = time_match.groups()
            label = label.strip().rstrip(":")
            annotation_marker = re.search(
                r"\s*[—–-]\s*(?:formal\s+)?reply\b",
                label,
                flags=re.IGNORECASE,
            )
            if annotation_marker:
                speaker = label[:annotation_marker.start()].strip()
                descriptor = (
                    label[annotation_marker.start():].strip()
                    + " "
                    + tail
                ).strip()
            else:
                speaker = label
                descriptor = tail
            if not speaker or len(speaker) > 120:
                continue

            snippets = re.findall(r"`([^`]+)`", tail)
            if not snippets:
                for following in lines[
                    line_index + 1 : min(len(lines), line_index + 8)
                ]:
                    clean = following.strip()
                    if not clean:
                        if snippets:
                            break
                        continue
                    if clean.startswith("#") or re.match(
                        r"^\s*(?:[-*]\s*)?\*\*\d{1,2}:\d{2}",
                        clean,
                    ):
                        break
                    snippets.extend(
                        re.findall(r"`([^`]+)`", clean)
                    )
                    if snippets:
                        break
            exact_text = "\n".join(
                " ".join(str(item).split())
                for item in snippets
                if str(item or "").strip()
            )[:4000]
            if not exact_text:
                continue

            target_match = re.search(
                r"(?:formal\s+)?reply(?:\s+to)?\s+"
                r"([A-Za-z][A-Za-z0-9_.-]{0,80})",
                descriptor,
                flags=re.IGNORECASE,
            )
            target = target_match.group(1) if target_match else None
            event_time = (
                f"{event_date}T{int(hour):02d}:{minute}:00"
            )
            signature = (
                event_time,
                speaker.casefold(),
                exact_text,
                str(target or "").casefold(),
                str(channel or ""),
            )
            if signature in seen_message_signatures:
                continue
            seen_message_signatures.add(signature)
            messages.append(
                {
                    "message_index": len(messages) + 1,
                    "event_time": event_time,
                    "source_time_precision": "minute_local",
                    "source_timezone": source_timezone,
                    "speaker_label": speaker,
                    "target_label": target,
                    "reply_descriptor": (
                        descriptor if target else None
                    ),
                    "formal_reply": bool(target),
                    "modality": "text",
                    "text": exact_text,
                }
            )
            if len(messages) >= 80:
                break
        if not messages:
            continue

        group_seed = (
            normalized_path
            + "\n"
            + heading
            + "\n"
            + "|".join(screenshot_names)
        )
        group_id = hashlib.sha256(
            group_seed.encode("utf-8")
        ).hexdigest()[:24]
        for message_index, message in enumerate(messages, start=1):
            message["message_key"] = (
                f"{group_id}-message-{message_index}"
            )
        payload = {
            "schema": "MSC-LT-CANONICAL-SCREENSHOT-DECODE-1.0",
            "group_id": group_id,
            "reference_path": normalized_path,
            "reference_artifact_class": "CURRENT_TIMELINE",
            "heading": heading[:1200],
            "event_date": event_date,
            "channel": channel,
            "source_timezone": source_timezone,
            "linked_screenshot_names": screenshot_names[:100],
            "messages": messages,
            "content_origin": "reanalyzed_canonical_reference_text",
            "ocr_performed": False,
            "image_semantics_inferred": False,
        }
        payload["section_sha256"] = hashlib.sha256(
            json.dumps(
                payload,
                sort_keys=True,
                ensure_ascii=False,
            ).encode("utf-8")
        ).hexdigest()
        groups.append(payload)
        if len(groups) >= 100:
            break
    return groups


def _learning_thor_timeline_candidate(
    value: Any,
    *,
    text: str,
    relative_path: str,
) -> dict[str, Any] | None:
    """Extract bounded LT chronology for Historian-only owner review.

    Growth-runtime ledgers/timelines and historical reconstructions are derived
    chronology. They can populate the Historian after review, but they never
    become live relational evidence or mutate wall/calibration state.
    """
    source_kind = _lt_timeline_source_kind(relative_path)
    if source_kind is None:
        return None

    events: list[dict[str, Any]] = []
    samples: list[dict[str, Any]] = []
    source_schema = None
    incomplete = 0

    if source_kind in {
        "event_ledger",
        "current_day_register",
    } and isinstance(value, list):
        metadata_row = next(
            (
                row
                for row in value
                if isinstance(row, dict)
                and str(row.get("record_type") or "").strip().upper()
                == "REGISTER_METADATA"
            ),
            None,
        )
        default_date = (
            str((metadata_row or {}).get("date") or "").strip()
            or None
        )
        source_schema = (
            str((metadata_row or {}).get("schema") or "").strip()
            or None
        )
        for index, row in enumerate(value[:200], start=1):
            if not isinstance(row, dict):
                continue
            record_type = str(
                row.get("record_type")
                or row.get("event_type")
                or "TIMELINE_RECORD"
            ).strip().upper()
            if record_type == "REGISTER_METADATA":
                continue
            event_time, precision = _lt_timeline_event_time(
                row,
                default_date=(
                    str(row.get("date") or "").strip()
                    or default_date
                ),
            )
            if not event_time:
                incomplete += 1
                continue
            event_key = str(
                row.get("record_id")
                or row.get("event_id")
                or row.get("packet_id")
                or f"row-{index}"
            ).strip()[:500]
            context_regime = (
                "historical_addendum"
                if "HISTORICAL" in record_type
                else record_type.lower()
            )
            channel = _lt_timeline_channel(row.get("channel"))
            events.append(
                {
                    "event_key": event_key,
                    "legacy_record_type": record_type,
                    "event_time": event_time,
                    "source_time_precision": precision,
                    "channel": channel,
                    "context_regime": context_regime[:200],
                    "summary": _lt_timeline_summary(row, record_type),
                    "runtime_eligible": False,
                    "historian_eligible": True,
                    "source_status": str(row.get("status") or "")[:300] or None,
                }
            )
            if row.get("sent_at") and row.get("resolved_at"):
                seconds = _lt_timeline_duration_seconds(
                    row.get("sent_at"),
                    row.get("resolved_at"),
                )
                if seconds is not None:
                    samples.append(
                        {
                            "event_key": event_key,
                            "channel": channel,
                            "context_regime": context_regime[:200],
                            "sample_kind": "legacy_resolution_latency",
                            "sample_seconds": seconds,
                            "eligible": False,
                            "exclusion_reason": (
                                "derived_learning_thor_timeline_record"
                            ),
                            "observed_at": str(row.get("resolved_at")),
                        }
                    )
            start = row.get("start")
            end = row.get("end")
            if start and end:
                seconds = _lt_timeline_duration_seconds(start, end)
                if seconds is not None:
                    samples.append(
                        {
                            "event_key": event_key,
                            "channel": channel,
                            "context_regime": context_regime[:200],
                            "sample_kind": "legacy_episode_window",
                            "sample_seconds": seconds,
                            "eligible": False,
                            "exclusion_reason": (
                                "derived_learning_thor_timeline_record"
                            ),
                            "observed_at": event_time,
                        }
                    )
    elif source_kind == "timeline_index" and isinstance(value, dict):
        source_schema = str(value.get("schema") or "").strip() or None
        cursors = (
            value.get("cursors")
            if isinstance(value.get("cursors"), dict)
            else {}
        )
        horizon = (
            str(
                cursors.get(
                    "current_day_exact_relational_messages_processed_through"
                )
                or cursors.get("formal_eod_source_horizon")
                or ""
            ).strip()
            or None
        )
        default_date = str(value.get("as_of_date") or "").strip() or None
        event_time, precision = _lt_timeline_event_time(
            {
                "processed_through": horizon,
                "date": default_date,
            },
            default_date=default_date,
        )
        if event_time:
            events.append(
                {
                    "event_key": "timeline-index",
                    "legacy_record_type": "TIMELINE_INDEX",
                    "event_time": event_time,
                    "source_time_precision": precision,
                    "channel": None,
                    "context_regime": "timeline_index",
                    "summary": (
                        "Timeline index checkpoint: "
                        + str(value.get("index_status") or "UNKNOWN")
                    )[:2000],
                    "runtime_eligible": False,
                    "historian_eligible": True,
                    "open_branch_count": len(
                        value.get("open_branches")
                        if isinstance(value.get("open_branches"), dict)
                        else {}
                    ),
                }
            )
        else:
            incomplete += 1
        branches = (
            value.get("open_branches")
            if isinstance(value.get("open_branches"), dict)
            else {}
        )
        for key, branch in list(branches.items())[:100]:
            if not isinstance(branch, dict):
                continue
            opened = str(branch.get("opened") or "").strip()
            if not opened or _lt_timeline_datetime(opened) is None:
                continue
            event_key = ("branch-" + str(key))[:500]
            events.append(
                {
                    "event_key": event_key,
                    "legacy_record_type": "TIMELINE_BRANCH",
                    "event_time": opened,
                    "source_time_precision": "timestamp",
                    "channel": None,
                    "context_regime": "timeline_branch",
                    "summary": (
                        "Timeline branch "
                        + str(key)
                        + ": "
                        + str(branch.get("status") or "UNKNOWN")
                    )[:2000],
                    "runtime_eligible": False,
                    "historian_eligible": True,
                }
            )
            resolved = str(
                branch.get("resolved")
                or branch.get("resolved_through")
                or ""
            ).strip()
            seconds = _lt_timeline_duration_seconds(opened, resolved)
            if seconds is not None:
                samples.append(
                    {
                        "event_key": event_key,
                        "channel": None,
                        "context_regime": "timeline_branch",
                        "sample_kind": "legacy_branch_resolution_window",
                        "sample_seconds": seconds,
                        "eligible": False,
                        "exclusion_reason": (
                            "derived_learning_thor_timeline_record"
                        ),
                        "observed_at": resolved,
                    }
                )
    elif source_kind in {
        "timeline_document",
        "historical_reconstruction",
    }:
        events, samples = _lt_timeline_markdown_candidate(
            text,
            relative_path=relative_path,
            source_kind=source_kind,
        )

    if not events:
        return None
    return {
        "schema": "MSC-LT-TIMELINE-CANDIDATE-1.0",
        "status": "candidate_ready",
        "source_kind": source_kind,
        "source_schema": source_schema,
        "source_timezone": next(
            (
                str(item.get("source_timezone"))
                for item in events
                if item.get("source_timezone")
            ),
            None,
        ),
        "relative_path": str(relative_path or ""),
        "event_count": len(events),
        "temporal_sample_count": len(samples),
        "incomplete_record_count": incomplete,
        "events": events,
        "temporal_samples": samples,
        "authoritative": False,
        "owner_review_required": True,
        "historian_eligible": True,
        "runtime_eligible": False,
        "derived_chronology": True,
        "wall_state_mutated": False,
        "calibration_state_mutated": False,
        "missing_fields_invented": False,
    }


def _structured_candidates(value: Any, *, source_characters: int) -> tuple[dict[str, Any] | None, list[dict[str, Any]]]:
    """Extract bounded human-readable source text and person-name candidates.

    This is deterministic source extraction, not semantic promotion. Person
    candidates are only unresolved mention evidence until Identity resolves or
    the owner confirms them.
    """
    text_values: list[str] = []
    text_seen: set[str] = set()
    people: list[dict[str, Any]] = []
    people_seen: set[str] = set()
    used = 0
    truncated = False
    redacted = 0
    redacted_seen: set[str] = set()

    def add_text(raw: Any) -> None:
        nonlocal used, truncated, redacted
        if not isinstance(raw, str):
            return
        safe_lines = []
        for raw_line in raw.splitlines() or [raw]:
            line = raw_line.rstrip()
            lowered = line.lower()
            secretish = any(
                token in lowered
                and any(mark in line for mark in ("=", ":", "=>"))
                for token in _SECRET_TOKENS
            )
            if secretish:
                redaction_key = line.strip()
                if redaction_key not in redacted_seen:
                    redacted_seen.add(redaction_key)
                    redacted += 1
                continue
            safe_lines.append(line)
        clean = "\n".join(safe_lines).strip()
        if not clean or clean in text_seen:
            return
        addition = len(clean) + (2 if text_values else 0)
        if used + addition > MAX_DOCUMENT_CANDIDATE_CHARS:
            remaining = MAX_DOCUMENT_CANDIDATE_CHARS - used
            if remaining > 80:
                clipped = clean[:remaining].rstrip()
                if clipped:
                    text_values.append(clipped)
                    text_seen.add(clipped)
                    used += len(clipped)
            truncated = True
            return
        text_values.append(clean)
        text_seen.add(clean)
        used += addition

    def add_person(raw: Any, path: tuple[str, ...]) -> None:
        if len(people) >= MAX_PERSON_CANDIDATES or not isinstance(raw, str):
            return
        clean = " ".join(raw.strip().split())
        normalized = re.sub(r"[^a-z0-9]+", " ", clean.casefold()).strip()
        if (
            not clean
            or not normalized
            or len(clean) > 160
            or normalized in people_seen
            or _secret_key(path[-1] if path else "")
        ):
            return
        # Avoid turning prose/content fields into identity candidates.
        if len(clean.split()) > 12 or "\n" in clean or "\r" in clean:
            return
        people_seen.add(normalized)
        people.append(
            {
                "raw_text": clean,
                "relationship_role": _candidate_person_role(path),
                "confidence": 0.86 if any(
                    re.sub(r"[^a-z0-9]+", "_", part.lower()).strip("_")
                    in {"author", "author_name", "speaker", "sender", "recipient", "participant", "person", "person_name", "display_name"}
                    for part in path
                ) else 0.72,
                "source_path": ".".join(path)[-500:],
            }
        )

    def collect_strings(node: Any, depth: int = 0) -> None:
        if depth > 6 or truncated:
            return
        if isinstance(node, str):
            add_text(node)
            return
        if isinstance(node, list):
            for child in node[:200]:
                collect_strings(child, depth + 1)
                if truncated:
                    break
            return
        if isinstance(node, dict):
            for key, child in list(node.items())[:200]:
                if _secret_key(str(key)):
                    continue
                collect_strings(child, depth + 1)
                if truncated:
                    break

    def visit(node: Any, path: tuple[str, ...] = (), depth: int = 0) -> None:
        if depth > 8:
            return
        if isinstance(node, dict):
            for key, child in list(node.items())[:300]:
                key_text = str(key)
                if _secret_key(key_text):
                    continue
                normalized_key = re.sub(r"[^a-z0-9]+", "_", key_text.lower()).strip("_")
                child_path = (*path, key_text)
                context = {
                    re.sub(r"[^a-z0-9]+", "_", part.lower()).strip("_")
                    for part in path
                }
                if normalized_key in _STRONG_PERSON_KEYS:
                    if isinstance(child, str):
                        add_person(child, child_path)
                    elif isinstance(child, list):
                        for item in child[:MAX_PERSON_CANDIDATES]:
                            if isinstance(item, str):
                                add_person(item, child_path)
                            elif isinstance(item, dict):
                                for name_key in ("name", "display_name", "username", "user_name"):
                                    if isinstance(item.get(name_key), str):
                                        add_person(item[name_key], (*child_path, name_key))
                    elif isinstance(child, dict):
                        for name_key in ("name", "display_name", "username", "user_name"):
                            if isinstance(child.get(name_key), str):
                                add_person(child[name_key], (*child_path, name_key))
                elif normalized_key == "name" and context & _PERSON_CONTEXT_TOKENS:
                    add_person(child, child_path)

                if normalized_key in _STRUCTURED_CONTENT_KEYS:
                    collect_strings(child)
                visit(child, child_path, depth + 1)
                if len(people) >= MAX_PERSON_CANDIDATES and truncated:
                    break
        elif isinstance(node, list):
            for idx, child in enumerate(node[:300]):
                visit(child, (*path, f"[{idx}]"), depth + 1)

    visit(value)
    document = None
    if text_values:
        candidate = "\n\n".join(text_values).strip()
        document = {
            "text": candidate,
            "characters": len(candidate),
            "source_characters": int(source_characters),
            "truncated": bool(truncated),
            "secret_like_lines_redacted": redacted,
            "review_state": "candidate_only",
            "authoritative": False,
            "structured_source": True,
        }
    return document, people[:MAX_PERSON_CANDIDATES]


def _document_candidate(text: str, suffix: str) -> dict[str, Any] | None:
    """Return bounded review-candidate text, never an authoritative semantic claim."""
    if suffix not in {".txt", ".md", ".markdown"}:
        return None
    kept: list[str] = []
    redacted = 0
    used = 0
    for raw_line in text.splitlines():
        line = raw_line.rstrip()
        lowered = line.lower()
        secretish = any(
            token in lowered
            and any(mark in line for mark in ("=", ":", "=>"))
            for token in _SECRET_TOKENS
        )
        if secretish:
            redacted += 1
            continue
        normalized = line[:2000]
        addition = len(normalized) + 1
        if used + addition > MAX_DOCUMENT_CANDIDATE_CHARS:
            break
        kept.append(normalized)
        used += addition
    candidate = "\n".join(kept).strip()
    if not candidate:
        return None
    return {
        "text": candidate,
        "characters": len(candidate),
        "source_characters": len(text),
        "truncated": len(candidate) < len(text),
        "secret_like_lines_redacted": redacted,
        "review_state": "candidate_only",
        "authoritative": False,
    }


def _system_signals(relative_path: str, structure: dict[str, Any], symbols: dict[str, Any], text: str) -> list[str]:
    haystack_parts = [relative_path]
    haystack_parts.extend(structure.get("top_level_keys") or [])
    haystack_parts.extend((structure.get("key_paths") or [])[:200])
    for values in symbols.values():
        if isinstance(values, list):
            haystack_parts.extend(str(value) for value in values[:100])
    haystack = " ".join(haystack_parts).lower()
    # Include only a bounded prefix of file text for signal detection; the text
    # itself is never returned.
    haystack += " " + text[:32768].lower()
    return sorted(token for token in _SYSTEM_TOKENS if token in haystack)


def analyze_content(
    path: Path,
    *,
    relative_path: str,
    media_type: str,
    max_bytes: int | None = None,
    owner_encoding: str | None = None,
) -> dict[str, Any]:
    limit = int(
        max_bytes
        if max_bytes is not None
        else os.getenv("MSC_INGEST_CONTENT_ANALYSIS_MAX_BYTES", str(DEFAULT_MAX_BYTES))
    )
    limit = max(64 * 1024, limit)
    suffix = Path(relative_path).suffix.lower()
    size = int(path.stat().st_size)
    base = {
        "schema": SCHEMA,
        "status": "not_applicable",
        "format": suffix.lstrip(".") or "unknown",
        "size_bytes": size,
        "analysis_limit_bytes": limit,
        "complete_file": False,
        "raw_text_copied_to_metadata": False,
        "secret_like_values_redacted": True,
        "semantic_status": "candidate_only",
        "owner_review_required_for_learning": True,
    }
    text_like = suffix in _TEXT_EXTENSIONS or str(media_type or "").startswith("text/")
    if not text_like:
        return base
    if size > limit:
        return {
            **base,
            "status": "deferred_too_large",
            "reason": f"text/config content exceeds deterministic analysis limit: {size} > {limit}",
        }

    # Bound the actual read even if the file grows after stat().
    with path.open("rb") as stream:
        raw = stream.read(limit + 1)
    if len(raw) > limit:
        return {**base, "status": "deferred_too_large", "reason": "analysis_read_limit"}
    text, decoding = decode_text(raw)
    if owner_encoding is not None:
        if owner_encoding not in {"cp1252","iso-8859-1","utf-16-le","utf-16-be"}:
            raise ValueError("unsupported_owner_encoding")
        try:
            text=raw.decode(owner_encoding,errors="strict")
            if "\x00" in text:
                raise UnicodeError("NUL")
            decoding={"schema":"MSC-INGEST-TEXT-DECODING-1.0","status":"decoded","encoding":owner_encoding,"bytes":len(raw),"lossy":False,"owner_selected":True}
        except UnicodeError:
            text=None
            decoding={"schema":"MSC-INGEST-TEXT-DECODING-1.0","status":"decode_failed","encoding":owner_encoding,"error_code":"owner_encoding_failed","lossy":False,"owner_selected":True}
    base["text_decoding"] = decoding
    if text is None:
        return {**base, "status": "decode_failed", "complete_file": True,
                "parse_error": decoding["error_code"], "person_candidates": [],
                "review_candidate_text_extracted": False}
    # CSV/TSV records never flow into generic semantic/person candidate extraction.
    if suffix in {".csv", ".tsv"}:
        try:
            structure = csv_structure(text, delimiter="\t" if suffix == ".tsv" else ",")
            return {**base, "status": "parsed_sample" if structure["truncated"] else "parsed",
                    "parser": "csv-structure", "complete_file": not structure["truncated"],
                    "structure": structure, "person_candidates": [],
                    "review_candidate_text_extracted": False}
        except (ValueError, csv.Error):
            return {**base, "status": "parse_failed_profiled", "parser": "csv-structure",
                    "parse_error": "invalid_or_overlimit_csv", "person_candidates": [],
                    "review_candidate_text_extracted": False}
    structure: dict[str, Any] = {}
    symbols: dict[str, Any] = {}
    parsed_value: Any | None = None
    parser_name = "text-profile"
    status = "profiled"
    error = None

    try:
        if suffix == ".json":
            parsed_value = json.loads(text)
            structure = _walk_structure(parsed_value)
            parser_name = "json"
            status = "parsed"
        elif suffix == ".jsonl":
            rows = []
            for line in text.splitlines()[:200]:
                if line.strip():
                    rows.append(json.loads(line))
            parsed_value = rows
            structure = _walk_structure(rows)
            structure["sampled_records"] = len(rows)
            parser_name = "jsonl-sample"
            status = "parsed_sample"
        elif suffix == ".toml":
            structure = _walk_structure(tomllib.loads(text))
            parser_name = "tomllib"
            status = "parsed"
        elif suffix in {".ini", ".cfg", ".conf"}:
            structure = _ini_profile(text)
            parser_name = "configparser"
            status = "parsed"
        elif suffix == ".properties":
            structure = _properties_profile(text)
            parser_name = "properties"
            status = "parsed"
        elif suffix in {".yaml", ".yml"}:
            structure = _yaml_profile(text)
            parser_name = "yaml-structure-profile"
            status = "structure_profiled"
        elif suffix == ".py":
            symbols = _python_symbols(text)
            structure = _text_profile(text)
            parser_name = "python-ast"
            status = "parsed"
        elif suffix in {".js", ".jsx", ".ts", ".tsx", ".java", ".kt", ".kts", ".gradle"}:
            symbols = _lexical_symbols(text)
            structure = _text_profile(text)
            parser_name = "lexical-symbol-profile"
            status = "structure_profiled"
        else:
            structure = _text_profile(text)
    except Exception as exc:
        status = "parse_failed_profiled"
        error = type(exc).__name__
        # Do not derive semantic candidates from a failed structured parse.
        return {**base, "status": status, "parser": parser_name,
                "parse_error": error, "complete_file": True,
                "structure": {"characters": len(text), "lines": text.count("\n") + bool(text)},
                "person_candidates": [], "review_candidate_text_extracted": False}

    signals = _system_signals(relative_path, structure, symbols, text)
    document_candidate = _document_candidate(text, suffix)
    person_candidates: list[dict[str, Any]] = []
    control_state_candidate = None
    calibration_state_candidate = None
    boundary_gate_candidate = None
    boundary_registry_candidate = None
    growth_telemetry_candidate = None
    longitudinal_report_candidate = None
    sirius_behavioral_envelope_candidate = None
    current_day_action_register_candidate = None
    interaction_candidate = None
    prediction_register_candidate = (
        _learning_thor_prediction_register_candidate(
            text,
            relative_path=relative_path,
        )
    )
    timeline_candidate = _learning_thor_timeline_candidate(
        parsed_value,
        text=text,
        relative_path=relative_path,
    )
    wall_candidate = extract_learning_thor_wall_candidate(
        text,
        relative_path=relative_path,
    )
    boundary_gate_candidate = _learning_thor_boundary_gate_candidate(
        text,
        relative_path=relative_path,
    )
    boundary_registry_candidate = (
        _learning_thor_boundary_registry_candidate(
            text,
            relative_path=relative_path,
        )
    )
    growth_telemetry_candidate = _learning_thor_growth_telemetry_candidate(
        text,
        relative_path=relative_path,
    )
    longitudinal_report_candidate = (
        extract_learning_thor_longitudinal_report_candidate(
            text,
            relative_path=relative_path,
        )
    )
    sirius_behavioral_envelope_candidate = (
        _learning_thor_sirius_behavioral_envelope_candidate(
            text,
            relative_path=relative_path,
        )
    )
    screenshot_decode_groups = (
        _learning_thor_screenshot_decode_groups(
            text,
            relative_path=relative_path,
        )
    )
    if parsed_value is not None:
        structured_document, person_candidates = _structured_candidates(
            parsed_value,
            source_characters=len(text),
        )
        if structured_document is not None:
            document_candidate = structured_document
        control_state_candidate = _learning_thor_control_state_candidate(
            parsed_value,
            relative_path=relative_path,
        )
        calibration_state_candidate = (
            _learning_thor_calibration_state_candidate(
                parsed_value,
                relative_path=relative_path,
            )
        )
        current_day_action_register_candidate = (
            _learning_thor_current_day_action_register_candidate(
                parsed_value,
                relative_path=relative_path,
            )
        )
    interaction_candidate = _learning_thor_interaction_candidate(
        current_day_action_register_candidate
    )
    result = {
        **base,
        "status": status,
        "parser": parser_name,
        "complete_file": True,
        "structure": structure,
        "symbols": symbols,
        "system_signals": signals,
        "system_definition_candidate": bool(signals),
        "document_candidate": document_candidate,
        "person_candidates": person_candidates,
        "review_candidate_text_extracted": bool(document_candidate),
        "learning_thor_control_state_candidate": control_state_candidate,
        "learning_thor_calibration_state_candidate": (
            calibration_state_candidate
        ),
        "learning_thor_current_day_action_register_candidate": (
            current_day_action_register_candidate
        ),
        "learning_thor_interaction_candidate": interaction_candidate,
        "learning_thor_prediction_register_candidate": (
            prediction_register_candidate
        ),
        "learning_thor_timeline_candidate": timeline_candidate,
        "learning_thor_wall_candidate": wall_candidate,
        "learning_thor_boundary_gate_candidate": boundary_gate_candidate,
        "learning_thor_boundary_registry_candidate": (
            boundary_registry_candidate
        ),
        "learning_thor_growth_telemetry_candidate": growth_telemetry_candidate,
        "learning_thor_longitudinal_report_candidate": (
            longitudinal_report_candidate
        ),
        "learning_thor_sirius_behavioral_envelope_candidate": (
            sirius_behavioral_envelope_candidate
        ),
        "learning_thor_screenshot_decode_groups": (
            screenshot_decode_groups
        ),
    }
    if error:
        result["parse_error"] = error[:1000]
    return result
