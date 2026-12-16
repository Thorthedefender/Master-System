"""Independent, aggregate-safe content extraction capability receipts."""
from pathlib import PurePosixPath

SCHEMA = "MSC-INGEST-EXTRACTION-COVERAGE-1.0"
PARSER_VERSION = "MSC-INGEST-CONTENT-ANALYSIS-1.0"
_FULL = {".json": "json", ".toml": "tomllib", ".ini": "configparser",
         ".cfg": "configparser", ".conf": "configparser", ".properties": "properties",
         ".py": "python-ast", ".csv": "csv-structure", ".tsv": "csv-structure"}
_PROFILE = {".yaml": "yaml-structure-profile", ".yml": "yaml-structure-profile",
            **{ext: "lexical-symbol-profile" for ext in (".js", ".jsx", ".ts", ".tsx",
                ".java", ".kt", ".kts", ".gradle")}}
_TEXT = frozenset({".txt", ".md", ".markdown", ".xml", ".html", ".css", ".sh", ".ps1", ".sql", ".csv"})
COVERAGE_STATES = frozenset({"structured_parsed", "sampled", "profile_only", "unsupported",
                             "deferred", "parse_failed", "decode_failed", "analysis_failed", "unknown_legacy"})


def extraction_coverage(relative_path, media_type, analysis):
    suffix = PurePosixPath(relative_path).suffix.lower()
    analysis = analysis if isinstance(analysis, dict) else {}
    status = analysis.get("status")
    if suffix in _FULL:
        capability = "structured"
        expected_parser = _FULL[suffix]
    elif suffix == ".jsonl":
        capability, expected_parser = "sampled", "jsonl-sample"
    elif suffix in _PROFILE:
        capability, expected_parser = "profile_only", _PROFILE[suffix]
    elif suffix in _TEXT or str(media_type or "").startswith("text/"):
        capability, expected_parser = "profile_only", "text-profile"
    else:
        capability, expected_parser = "unsupported", None
    if status == "analysis_failed":
        coverage = "analysis_failed"
    elif status == "decode_failed":
        coverage = "decode_failed"
    elif status == "parse_failed_profiled":
        coverage = "parse_failed"
    elif status == "deferred_too_large":
        coverage = "deferred"
    elif capability == "unsupported" or status == "not_applicable":
        coverage = "unsupported"
    elif status == "parsed" and capability == "structured" and analysis.get("parser") == expected_parser:
        coverage = "structured_parsed"
    elif status == "parsed_sample" and capability in {"sampled", "structured"}:
        coverage = "sampled"
    elif status in {"profiled", "structure_profiled"}:
        coverage = "profile_only"
    else:
        coverage = "unknown_legacy"
    return {"schema": SCHEMA, "parser_version": PARSER_VERSION,
            "capability": capability, "expected_parser": expected_parser, "coverage": coverage,
            "full_structural_parse": coverage == "structured_parsed",
            "semantic_completion_claimed": False, "review_decision_changed": False}
