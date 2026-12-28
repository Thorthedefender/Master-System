"""GAP-010: inspect an authorized local copy of the missing compiled Thor source.

No source retrieval, execution, import, or compilation to executable code.
Static syntax inventory is not semantic equivalence or a security assessment.
"""
from __future__ import annotations

import ast
import hashlib
import io
import re
import tokenize
from collections import Counter
from typing import Any

SCHEMA = "MSC-COMPILED-THOR-SOURCE-INSPECTION-1.0"
CAPTURE_SCHEMA = "MSC-COMPILED-THOR-SOURCE-CAPTURE-1.0"
SOURCE_FILENAME = "thor_master_system_compiled.py"
MAX_SOURCE_BYTES = 1024 * 1024
_SHA = re.compile(r"[0-9a-f]{64}")


def _text(value: Any, field: str) -> str:
    if (not isinstance(value, str) or not value.strip() or value != value.strip()
            or len(value) > 1000 or any(ord(c) < 32 or ord(c) == 127 for c in value)):
        raise ValueError("GAP-010 invalid " + field)
    return value


def _structure(tree: ast.Module) -> dict[str, Any]:
    nodes = list(ast.walk(tree))
    symbols = []
    imports = []
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            symbols.append({"name": node.name, "kind": type(node).__name__,
                            "line": node.lineno})
    for node in nodes:
        if isinstance(node, ast.Import):
            imports.extend({"kind": "import", "module": a.name,
                            "line": node.lineno} for a in node.names)
        elif isinstance(node, ast.ImportFrom):
            imports.append({"kind": "from", "module": "." * node.level + (node.module or ""),
                            "line": node.lineno})
    # Counts are syntactic indicators, not a complete call graph.
    return {
        "top_level_symbols": symbols,
        "import_references": imports,
        "top_level_statement_counts": dict(sorted(Counter(type(n).__name__ for n in tree.body).items())),
        "ast_node_count": len(nodes),
        "call_expression_count": sum(isinstance(n, ast.Call) for n in nodes),
        "function_definition_count": sum(isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) for n in nodes),
        "class_definition_count": sum(isinstance(n, ast.ClassDef) for n in nodes),
    }


def inspect_compiled_thor_source(*, capture: dict | None = None) -> dict[str, Any]:
    """Hash supplied source bytes and inventory Python syntax, without running it.

    Caller must establish authorization and provenance independently. An optional
    digest declaration is compared against the supplied bytes, not authenticated.
    """
    result = {
        "schema": SCHEMA,
        "gap_status": "OPEN_COMPILED_SOURCE_RECOVERY_LIMITATION",
        "source_filename": SOURCE_FILENAME,
        "inspection_status": "UNKNOWN_SOURCE_BYTES_NOT_SUPPLIED",
        "capture": None,
        "static_structure": None,
        "source_authenticity_verified": False,
        "original_byte_identity_verified": False,
        "code_level_parity_verified": False,
        "orchestration_parity_verified": False,
        "security_review_completed": False,
        "source_executed": False,
        "source_imported": False,
        "native_ingest_performed": False,
    }
    if capture is None:
        return result
    if not isinstance(capture, dict) or set(capture) != {
        "schema", "project_id", "source_ref", "version_ref", "filename",
        "raw_bytes", "expected_sha256"
    } or capture["schema"] != CAPTURE_SCHEMA:
        raise ValueError("GAP-010 invalid capture envelope")
    if capture["filename"] != SOURCE_FILENAME:
        raise ValueError("GAP-010 unexpected source filename")
    project = _text(capture["project_id"], "project ID")
    source = _text(capture["source_ref"], "source reference")
    version = capture["version_ref"]
    if version is not None:
        version = _text(version, "version reference")
    payload = capture["raw_bytes"]
    if type(payload) is not bytes or len(payload) > MAX_SOURCE_BYTES:
        raise ValueError("GAP-010 source capture must be bounded bytes")
    expected = capture["expected_sha256"]
    if expected is not None and (not isinstance(expected, str) or not _SHA.fullmatch(expected)):
        raise ValueError("GAP-010 invalid expected digest")
    digest = hashlib.sha256(payload).hexdigest()
    result["capture"] = {
        "project_id": project, "source_ref": source, "version_ref": version,
        "supplied_source_sha256": digest, "supplied_source_byte_length": len(payload),
        "expected_sha256_claim": expected,
        "digest_claim_matches": None if expected is None else expected == digest,
        "detected_python_encoding": None,
    }
    if expected is not None and expected != digest:
        result["inspection_status"] = "SUPPLIED_DIGEST_CONFLICT"
        return result
    if not payload or not payload.strip():
        result["inspection_status"] = "EMPTY_SOURCE_CAPTURE"
        return result
    try:
        encoding, _ = tokenize.detect_encoding(io.BytesIO(payload).readline)
        result["capture"]["detected_python_encoding"] = encoding
        text = payload.decode(encoding, errors="strict")
    except (SyntaxError, UnicodeError, LookupError):
        result["inspection_status"] = "SOURCE_ENCODING_REJECTED"
        return result
    try:
        tree = ast.parse(text, filename=SOURCE_FILENAME, mode="exec")
        result["static_structure"] = _structure(tree)
    except (SyntaxError, ValueError, RecursionError, OverflowError):
        result["inspection_status"] = "STATIC_SYNTAX_INSPECTION_FAILED"
        return result
    result["inspection_status"] = "STATIC_STRUCTURE_INSPECTED"
    return result
