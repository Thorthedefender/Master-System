"""Bounded, provenance-safe structural analysis for ingest artifacts.

This module deliberately performs deterministic local parsing only. It extracts
structure, symbols, safe configuration values, and system/component signals.
It never promotes semantic interpretation to truth and never copies secret-like
configuration values into ingest metadata.
"""
from __future__ import annotations

import ast
import configparser
import json
import os
import re
import tomllib
from pathlib import Path
from typing import Any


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
    ".sql", ".csv",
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
    normalized = re.sub(r"[^a-z0-9]+", "_", str(value or "").lower()).strip("_")
    return any(token in normalized for token in _SECRET_TOKENS)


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


def _markdown_labeled_block(
    section: str,
    labels: tuple[str, ...],
) -> str:
    label_pattern = "|".join(re.escape(label) for label in labels)
    match = re.search(
        rf"(?ims)^\\*\\*(?:{label_pattern}):?\\*\\*\\s*(.*?)"
        rf"(?=^\\*\\*[^\\n]+\\*\\*|^##\\s+|\\Z)",
        section,
    )
    return match.group(1).strip() if match else ""


def _markdown_conditions(block: str) -> list[str]:
    if not block:
        return []
    bullets = [
        re.sub(r"^[-*]\\s+", "", line).strip()
        for line in block.splitlines()
        if re.match(r"^\\s*[-*]\\s+\\S", line)
    ]
    if bullets:
        return [item[:2000] for item in bullets[:50] if item]
    compact = " ".join(
        line.strip() for line in block.splitlines() if line.strip()
    )
    return [compact[:4000]] if compact else []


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
        r"(?im)^\\*\\*Source horizon at registration:\\*\\*\\s*(.+?)\\s*$",
        text,
    )
    evidence_cutoff = (
        cutoff_match.group(1).strip()
        if cutoff_match
        else ""
    )
    naturalistic_only = bool(
        re.search(r"(?i)naturalistic observation only", text)
    )

    sections = re.split(r"(?m)^##\\s+", text)
    predictions: list[dict[str, Any]] = []
    incomplete: list[dict[str, Any]] = []
    for raw in sections[1:]:
        heading, _, body = raw.partition("\\n")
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
            r"(LT-PRED-[A-Za-z0-9_.-]+|P\\d+)",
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
        "growth engine runtime/daily/" not in normalized_path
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

    raw = path.read_bytes()
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError:
        text = raw.decode("utf-8", errors="replace")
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
        error = f"{type(exc).__name__}: {exc}"
        structure = _text_profile(text)

    signals = _system_signals(relative_path, structure, symbols, text)
    document_candidate = _document_candidate(text, suffix)
    person_candidates: list[dict[str, Any]] = []
    control_state_candidate = None
    current_day_action_register_candidate = None
    prediction_register_candidate = (
        _learning_thor_prediction_register_candidate(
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
        current_day_action_register_candidate = (
            _learning_thor_current_day_action_register_candidate(
                parsed_value,
                relative_path=relative_path,
            )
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
        "learning_thor_current_day_action_register_candidate": (
            current_day_action_register_candidate
        ),
        "learning_thor_prediction_register_candidate": (
            prediction_register_candidate
        ),
    }
    if error:
        result["parse_error"] = error[:1000]
    return result
