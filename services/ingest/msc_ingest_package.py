from __future__ import annotations

import hashlib
import json
import re
from pathlib import PurePosixPath
from typing import Any, Iterable


LT_SUMMARY = "04_PACKAGE_SUMMARY.json"
LT_MANIFEST = "01_FILE_MANIFEST.jsonl"
LT_README = "00_MSC_INGEST_README.md"
LT_PACKAGE_PREFIX = "MSC-LT-INGEST-"


def _truthy(value: Any) -> bool:
    return str(value or "").strip().lower() in {"1", "true", "yes", "on"}


def _slug(value: str) -> str:
    value = re.sub(r"[^a-z0-9._-]+", "-", str(value or "").strip().lower())
    return re.sub(r"-{2,}", "-", value).strip("-._") or "unknown"


def _find_member(names: Iterable[str], basename: str) -> str | None:
    matches = [name for name in names if PurePosixPath(name).name == basename]
    if not matches:
        return None
    return sorted(matches, key=lambda value: (value.count("/"), len(value), value))[0]


def _raw_project_prefix(manifest_member: str) -> str:
    root = str(PurePosixPath(manifest_member).parent)
    return (root + "/raw_project/").lstrip("./")


def _project_route(artifact_class: str, era: str) -> tuple[str, str, str]:
    cls = str(artifact_class or "").strip().upper()
    era_slug = _slug(era)

    if cls == "RAW_SCREENSHOT":
        return "knowledge", "raw_evidence", f"knowledge/learning-thor/{era_slug}/raw-screenshots"
    if cls == "CURRENT_TIMELINE":
        return "timeline", "timeline_or_event_data", f"timeline/learning-thor/{era_slug}"
    if cls in {"CURRENT_WALL_OR_RECALCULATION", "CANONICAL_HISTORICAL_RECONSTRUCTION"}:
        return "knowledge", "knowledge_artifact", f"knowledge/learning-thor/{era_slug}"
    if cls in {"GROWTH_ENGINE_RUNTIME_OR_CONFIG", "PERSONAL_GROWTH_RUNTIME"}:
        return "growth", "growth_data", "growth/Thor"
    if cls == "DECODER":
        return "archive", "decoder_model", "project/learning-thor/decoder"
    if cls == "CALIBRATION":
        return "archive", "calibration_model", "project/learning-thor/calibration"
    if cls in {"FORECAST_OR_PREDICTION", "SIMULATION_OR_SANDBOX"}:
        return "archive", "model_output", "project/learning-thor/non-observational-model-output"
    if cls in {"PROTOCOL_OR_ARCHITECTURE", "PROJECT_CONTROL_LIST", "MODEL_OR_PROJECT_ARTIFACT"}:
        return "archive", "project_artifact", "project/learning-thor/model-and-control"
    return "archive", "project_artifact", "project/learning-thor/package"


def _related_people(row: dict[str, Any]) -> list[str]:
    related: list[str] = []
    if _truthy(row.get("ellie_side_evidence")):
        related.extend(["Thor", "Els"])
    if _truthy(row.get("thor_growth_evidence")) and "Thor" not in related:
        related.append("Thor")
    return related


def _primary_person(row: dict[str, Any]) -> str | None:
    if _truthy(row.get("thor_growth_evidence")) and not _truthy(row.get("ellie_side_evidence")):
        return "Thor"
    return None


def _reference_map(zf: Any, manifest_rows: list[dict[str, Any]], raw_prefix: str) -> dict[str, list[str]]:
    screenshot_names = {
        PurePosixPath(str(row.get("relative_path") or "")).name
        for row in manifest_rows
        if str(row.get("artifact_class") or "").upper() == "RAW_SCREENSHOT"
    }
    screenshot_names.discard("")
    if not screenshot_names:
        return {}

    refs: dict[str, list[str]] = {}
    text_suffixes = {".md", ".txt", ".json", ".jsonl", ".csv"}
    for row in manifest_rows:
        rel = str(row.get("relative_path") or "").replace("\\", "/").strip("/")
        suffix = PurePosixPath(rel).suffix.lower()
        if not rel or suffix not in text_suffixes:
            continue
        member = raw_prefix + rel
        try:
            info = zf.getinfo(member)
        except KeyError:
            continue
        if int(info.file_size) > 8 * 1024 * 1024:
            continue
        try:
            text = zf.read(member).decode("utf-8", errors="ignore")
        except Exception:
            continue
        for name in set(re.findall(r"(?<![A-Za-z0-9_.-])(\d+\.(?:jpg|jpeg|png|webp))(?![A-Za-z0-9_.-])", text, flags=re.I)):
            canonical = next((x for x in screenshot_names if x.lower() == name.lower()), None)
            if canonical:
                refs.setdefault(canonical, []).append(rel)

    for key, values in list(refs.items()):
        refs[key] = sorted(set(values))[:100]
    return refs


def inspect_learning_thor_package(zf: Any) -> dict[str, Any] | None:
    """Recognize a curated Learning Thor package without staging or hashing payload files."""
    names = [str(name) for name in zf.namelist()]
    summary_member = _find_member(names, LT_SUMMARY)
    manifest_member = _find_member(names, LT_MANIFEST)
    readme_member = _find_member(names, LT_README)
    if not summary_member or not manifest_member or not readme_member:
        return None

    summary = json.loads(zf.read(summary_member).decode("utf-8"))
    version = str(summary.get("package_version") or "")
    if not version.startswith(LT_PACKAGE_PREFIX):
        return None

    manifest_bytes = zf.read(manifest_member)
    declared_rows = [line for line in manifest_bytes.decode("utf-8-sig").splitlines() if line.strip()]
    expected_count = int(summary.get("raw_project_file_count") or 0)
    if expected_count and len(declared_rows) != expected_count:
        raise ValueError(
            f"Learning Thor package manifest count mismatch: {len(declared_rows)} != {expected_count}"
        )

    return {
        "kind": "learning-thor-full-ingest",
        "source_project": "Learning Thor",
        "version": version,
        "manifest_member": manifest_member,
        "summary_member": summary_member,
        "readme_member": readme_member,
        "raw_project_file_count": len(declared_rows),
        "raw_screenshot_count": int(summary.get("raw_screenshot_count") or 0),
        "historical_raw_screenshot_pixels_present": bool(
            summary.get("historical_raw_screenshot_pixels_present")
        ),
        "trusted_package_manifest": True,
    }


def parse_learning_thor_package(zf: Any) -> dict[str, Any] | None:
    """Translate a packaged Learning Thor corpus into MSC's trusted ingest manifest.

    The package's own manifest remains authoritative for provenance/classification.
    This translator does not invent screenshot semantics. It only preserves the
    package's declared evidence role and links raw screenshots to package text that
    explicitly references the same source filename.
    """
    names = [str(name) for name in zf.namelist()]
    summary_member = _find_member(names, LT_SUMMARY)
    manifest_member = _find_member(names, LT_MANIFEST)
    readme_member = _find_member(names, LT_README)
    if not summary_member or not manifest_member or not readme_member:
        return None

    summary = json.loads(zf.read(summary_member).decode("utf-8"))
    version = str(summary.get("package_version") or "")
    if not version.startswith(LT_PACKAGE_PREFIX):
        return None

    rows: list[dict[str, Any]] = []
    for line in zf.read(manifest_member).decode("utf-8-sig").splitlines():
        if not line.strip():
            continue
        item = json.loads(line)
        if not isinstance(item, dict):
            raise ValueError("Learning Thor package manifest rows must be JSON objects")
        rows.append(item)

    expected_count = int(summary.get("raw_project_file_count") or 0)
    if expected_count and len(rows) != expected_count:
        raise ValueError(
            f"Learning Thor package manifest count mismatch: {len(rows)} != {expected_count}"
        )

    raw_prefix = _raw_project_prefix(manifest_member)
    refs = _reference_map(zf, rows, raw_prefix)
    artifacts: list[dict[str, Any]] = []

    for row in rows:
        project_rel = str(row.get("relative_path") or "").replace("\\", "/").strip("/")
        if not project_rel:
            raise ValueError("Learning Thor package manifest row is missing relative_path")
        member_path = raw_prefix + project_rel
        try:
            info = zf.getinfo(member_path)
        except KeyError as exc:
            raise ValueError(f"Learning Thor package is missing manifest member: {project_rel}") from exc

        expected_sha = str(row.get("sha256") or "").strip().lower()
        if len(expected_sha) != 64:
            raise ValueError(f"Learning Thor package has invalid sha256 for {project_rel}")

        artifact_class = str(row.get("artifact_class") or "").strip().upper()
        era = str(row.get("era") or "").strip()
        domain, artifact_type, destination = _project_route(artifact_class, era)
        related = _related_people(row)
        filename = PurePosixPath(project_rel).name
        canonical_refs = refs.get(filename, []) if artifact_class == "RAW_SCREENSHOT" else []
        duplicate_size = int(row.get("duplicate_group_size") or 1)

        artifacts.append({
            "path": member_path,
            "domain": domain,
            "artifact_type": artifact_type,
            "destination": destination,
            "person_ref": _primary_person(row),
            "project_scoped": domain in {"knowledge", "timeline", "archive"},
            "trusted_package_manifest": True,
            "package_version": version,
            "project_relative_path": project_rel,
            "era": era,
            "artifact_class": artifact_class,
            "source_tier": str(row.get("source_tier") or ""),
            "ellie_side_evidence": _truthy(row.get("ellie_side_evidence")),
            "thor_growth_evidence": _truthy(row.get("thor_growth_evidence")),
            "raw_source": _truthy(row.get("raw_source")),
            "related_person_refs": related,
            "expected_sha256": expected_sha,
            "manifest_size_bytes": int(row.get("size_bytes") or info.file_size),
            "evidence_credit": "zero_additional_credit" if duplicate_size > 1 else "eligible_once",
            "duplicate_group_size": duplicate_size,
            "duplicate_paths": str(row.get("duplicate_paths") or ""),
            "notes": str(row.get("notes") or ""),
            "canonical_reference_paths": canonical_refs,
            "canonical_decode_available": bool(canonical_refs),
        })

    package_root = str(PurePosixPath(manifest_member).parent)
    declared_members = {item["path"] for item in artifacts}
    for name in names:
        if name.endswith("/") or name in declared_members:
            continue
        if not name.startswith(package_root + "/"):
            continue
        base = PurePosixPath(name).name
        if base in {LT_MANIFEST}:
            continue
        artifacts.append({
            "path": name,
            "domain": "archive",
            "artifact_type": "package_control_artifact",
            "destination": "project/learning-thor/package-control",
            "project_scoped": True,
            "trusted_package_manifest": True,
            "package_version": version,
            "artifact_class": "PACKAGE_CONTROL",
            "source_tier": "CONTROL_ARTIFACT",
            "related_person_refs": [],
            "evidence_credit": "none",
        })

    return {
        "schema": "MSC-INGEST-MANIFEST-1.0",
        "source_project": "Learning Thor",
        "defaults": {
            "source_project": "Learning Thor",
            "trusted_package_manifest": True,
            "package_version": version,
        },
        "artifacts": artifacts,
        "package": {
            "kind": "learning-thor-full-ingest",
            "version": version,
            "manifest_member": manifest_member,
            "summary_member": summary_member,
            "readme_member": readme_member,
            "raw_project_file_count": len(rows),
            "raw_screenshot_count": int(summary.get("raw_screenshot_count") or 0),
            "historical_raw_screenshot_pixels_present": bool(
                summary.get("historical_raw_screenshot_pixels_present")
            ),
        },
    }


def verify_manifest_artifact(hints: dict[str, Any], *, sha256: str, size_bytes: int) -> None:
    if not hints.get("trusted_package_manifest"):
        return
    expected_sha = str(hints.get("expected_sha256") or "").strip().lower()
    if expected_sha and expected_sha != str(sha256).lower():
        raise ValueError(
            f"trusted package sha256 mismatch for {hints.get('project_relative_path') or hints.get('path')}"
        )
    expected_size = hints.get("manifest_size_bytes")
    if expected_size is not None and int(expected_size) != int(size_bytes):
        raise ValueError(
            f"trusted package size mismatch for {hints.get('project_relative_path') or hints.get('path')}"
        )
