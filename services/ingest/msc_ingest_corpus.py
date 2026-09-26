from __future__ import annotations

import csv
import hashlib
import io
import json
import re
from pathlib import PurePosixPath
from typing import Any, Optional


CANONICAL_CLASSES = {"CURRENT_TIMELINE", "CURRENT_WALL_OR_RECALCULATION", "CANONICAL_HISTORICAL_RECONSTRUCTION"}
TEXT_EXTS = {".md", ".txt", ".json", ".jsonl", ".csv", ".yaml", ".yml"}


def _safe(value: str) -> str:
    path = PurePosixPath(str(value or "").replace("\\", "/"))
    parts = [x for x in path.parts if x not in ("", ".")]
    if path.is_absolute() or not parts or any(x == ".." for x in parts):
        raise ValueError("unsafe corpus path")
    return "/".join(parts)


def _bool(value: Any) -> bool:
    return value is True or str(value or "").strip().lower() in {"1", "true", "yes", "on"}


def _slug(value: str) -> str:
    value = re.sub(r"[^a-z0-9._-]+", "-", str(value or "").strip().lower())
    return re.sub(r"-{2,}", "-", value).strip("-._")[:96] or "project"


def _project_name(root: str) -> str:
    name = PurePosixPath(root).name
    name = re.sub(r"^MSC[_ -]*", "", name, flags=re.I)
    name = re.sub(r"[_ -]*INGEST$", "", name, flags=re.I)
    return re.sub(r"[_-]+", " ", name).strip() or "Imported Project"


def _manifest_rows(raw: bytes, jsonl: bool) -> list[dict[str, Any]]:
    if jsonl:
        rows = []
        for line in raw.decode("utf-8-sig").splitlines():
            if line.strip():
                obj = json.loads(line)
                if not isinstance(obj, dict):
                    raise ValueError("corpus JSONL rows must be objects")
                rows.append(obj)
        return rows
    return [dict(x) for x in csv.DictReader(io.StringIO(raw.decode("utf-8-sig")))]


def detect_corpus_package(zf: Any) -> Optional[dict[str, Any]]:
    """Read an MSC self-describing ingest corpus without inventing semantics."""
    infos = [x for x in zf.infolist() if not x.is_dir()]
    names = [_safe(x.filename) for x in infos]
    lookup = {safe.lower(): info.filename for safe, info in zip(names, infos)}
    manifests = [x for x in names if PurePosixPath(x).name.lower() in {"01_file_manifest.jsonl", "01_file_manifest.csv"}]
    if not manifests:
        return None
    manifests.sort(key=lambda x: (0 if x.lower().endswith(".jsonl") else 1, len(x)))
    manifest_path = manifests[0]
    rows = _manifest_rows(zf.read(lookup[manifest_path.lower()]), manifest_path.lower().endswith(".jsonl"))
    root = str(PurePosixPath(manifest_path).parent).strip(".")
    raw_prefix = (root + "/raw_project").strip("/")
    summary_path = (root + "/04_PACKAGE_SUMMARY.json").strip("/")
    summary = {}
    if summary_path.lower() in lookup:
        value = json.loads(zf.read(lookup[summary_path.lower()]).decode("utf-8"))
        if isinstance(value, dict):
            summary = value
    project_name = str(summary.get("source_project") or "").strip() or _project_name(root)
    project_ref = _slug(project_name)

    entries: list[dict[str, Any]] = []
    by_archive: dict[str, dict[str, Any]] = {}
    by_sha: dict[str, list[dict[str, Any]]] = {}
    for raw in rows:
        rel = _safe(str(raw.get("relative_path") or raw.get("path") or ""))
        sha = str(raw.get("sha256") or "").lower().strip()
        if not re.fullmatch(r"[0-9a-f]{64}", sha):
            raise ValueError(f"invalid corpus sha256 for {rel}")
        entry = {
            "relative_path": rel,
            "filename": str(raw.get("filename") or PurePosixPath(rel).name),
            "sha256": sha,
            "size_bytes": int(raw.get("size_bytes") or 0),
            "artifact_class": str(raw.get("artifact_class") or "UNCLASSIFIED").strip(),
            "era": str(raw.get("era") or "UNSPECIFIED").strip(),
            "source_tier": str(raw.get("source_tier") or "UNSPECIFIED").strip(),
            "event_date": str(raw.get("event_date_from_path") or "").strip() or None,
            "ellie_side_evidence": _bool(raw.get("ellie_side_evidence")),
            "thor_growth_evidence": _bool(raw.get("thor_growth_evidence")),
            "raw_source": _bool(raw.get("raw_source")),
            "manifest_member": True,
            "notes": str(raw.get("notes") or "").strip(),
        }
        entries.append(entry)
        by_archive[_safe(raw_prefix + "/" + rel)] = entry
        by_sha.setdefault(sha, []).append(entry)

    canonical_text: list[tuple[str, str]] = []
    entry_by_rel = {x["relative_path"]: x for x in entries}
    for entry in entries:
        if entry["artifact_class"] not in CANONICAL_CLASSES or PurePosixPath(entry["relative_path"]).suffix.lower() not in TEXT_EXTS:
            continue
        member = lookup.get(_safe(raw_prefix + "/" + entry["relative_path"]).lower())
        if member:
            canonical_text.append((entry["relative_path"], zf.read(member).decode("utf-8", errors="ignore")))

    for entry in entries:
        if entry["artifact_class"] != "RAW_SCREENSHOT":
            continue
        refs = sorted({rel for rel, text in canonical_text if entry["filename"] in text or entry["relative_path"] in text})
        entry["decoder"] = {"status": "linked_prior_canonical_decode" if refs else "pending_decoder", "canonical_decode_refs": refs}

    # Package manifests/readmes/reports are provenance controls, not project
    # observations. Keep them auditable and auto-archive them separately.
    control_entries: list[dict[str, Any]] = []
    root_prefix = (root + "/").strip("/")
    raw_prefix_slash = raw_prefix.rstrip("/") + "/"
    for safe in names:
        if safe.startswith(raw_prefix_slash):
            continue
        if root and not safe.startswith(root_prefix):
            continue
        raw_bytes = zf.read(lookup[safe.lower()])
        control_rel = str(PurePosixPath("_package") / PurePosixPath(safe).relative_to(root)) if root else str(PurePosixPath("_package") / safe)
        control = {
            "relative_path": _safe(control_rel),
            "filename": PurePosixPath(safe).name,
            "sha256": hashlib.sha256(raw_bytes).hexdigest(),
            "size_bytes": len(raw_bytes),
            "artifact_class": "INGEST_PACKAGE_CONTROL",
            "era": "PACKAGE",
            "source_tier": "PACKAGE_CONTROL",
            "event_date": None,
            "ellie_side_evidence": False,
            "thor_growth_evidence": False,
            "raw_source": False,
            "manifest_member": False,
            "notes": "self-describing ingest package control/provenance",
        }
        control_entries.append(control)
        by_archive[safe] = control
        by_sha.setdefault(control["sha256"], []).append(control)

    # Duplicate screenshots inherit a prior decode by identical bytes but never gain evidence credit twice.
    for sha, group in by_sha.items():
        canonical = sorted(x["relative_path"] for x in group)[0]
        inherited = sorted({ref for x in group for ref in (x.get("decoder") or {}).get("canonical_decode_refs", [])})
        for entry in group:
            if entry["artifact_class"] == "RAW_SCREENSHOT" and inherited and not entry["decoder"]["canonical_decode_refs"]:
                entry["decoder"] = {"status": "linked_prior_decode_via_duplicate_sha", "canonical_decode_refs": inherited}
            entry["duplicate"] = {
                "group_size": len(group),
                "canonical_path": canonical,
                "zero_additional_evidence_credit": len(group) > 1 and entry["relative_path"] != canonical,
            }

    return {
        "package_version": str(summary.get("package_version") or "MSC-CORPUS-1.0"),
        "project_name": project_name,
        "project_ref": project_ref,
        "root": root,
        "raw_prefix": raw_prefix,
        "summary": summary,
        "entries": entries,
        "by_archive": by_archive,
        "by_sha": by_sha,
        "entry_by_rel": entry_by_rel,
        "control_entries": control_entries,
        "all_entries": entries + control_entries,
    }


def package_summary(package: dict[str, Any]) -> dict[str, Any]:
    classes: dict[str, int] = {}
    decoders: dict[str, int] = {}
    for entry in package["entries"]:
        classes[entry["artifact_class"]] = classes.get(entry["artifact_class"], 0) + 1
        if entry["artifact_class"] == "RAW_SCREENSHOT":
            status = entry["decoder"]["status"]
            decoders[status] = decoders.get(status, 0) + 1
    return {
        "package_version": package["package_version"],
        "project_name": package["project_name"],
        "project_ref": package["project_ref"],
        "entry_count": len(package["entries"]),
        "control_entry_count": len(package.get("control_entries") or []),
        "artifact_class_counts": classes,
        "decoder_counts": decoders,
    }


def entry_hints(entry: dict[str, Any], package: dict[str, Any]) -> dict[str, Any]:
    cls = entry["artifact_class"].upper()
    project = package["project_ref"]
    if cls in {"PERSONAL_GROWTH_RUNTIME", "GROWTH_ENGINE_RUNTIME_OR_CONFIG"}:
        return {"domain": "growth", "artifact_type": "growth_runtime", "person_ref": "Thor", "destination": "growth/Thor", "auto_stage": True}
    if cls == "CALIBRATION":
        return {"domain": "calibration", "artifact_type": "calibration_candidate", "destination": f"calibration/candidates/{project}", "candidate_only": True, "auto_stage": True}
    if cls == "RAW_SCREENSHOT":
        return {"domain": "archive", "artifact_type": "raw_screenshot", "destination": f"project/{project}/source-evidence", "auto_stage": True}
    if cls == "CURRENT_TIMELINE":
        return {"domain": "archive", "artifact_type": "timeline_source", "destination": f"project/{project}/timeline", "auto_stage": True}
    class_slug = _slug(cls)
    return {"domain": "archive", "artifact_type": class_slug, "destination": f"project/{project}/{class_slug}", "auto_stage": True}


def entry_metadata(entry: dict[str, Any], package: dict[str, Any]) -> dict[str, Any]:
    return {
        "corpus": {
            "package_version": package["package_version"], "project_name": package["project_name"], "project_ref": package["project_ref"],
            "artifact_class": entry["artifact_class"], "era": entry["era"], "source_tier": entry["source_tier"], "event_date": entry["event_date"],
            "ellie_side_evidence": entry["ellie_side_evidence"], "thor_growth_evidence": entry["thor_growth_evidence"], "raw_source": entry["raw_source"],
            "notes": entry["notes"], "manifest_member": bool(entry.get("manifest_member")),
            "duplicate": entry.get("duplicate") or {},
            "provenance_rules": {"duplicate_zero_credit": True, "growth_not_relational_evidence": True, "simulation_not_observation": True, "historical_current_separation": True},
        },
        "decoder": entry.get("decoder") or {},
    }


def _match_existing_group(
    entries: list[dict[str, Any]],
    rows: list[dict[str, Any]],
) -> list[tuple[dict[str, Any], dict[str, Any], str]]:
    """Match duplicate-SHA groups without letting SHA fallback steal a filename match."""
    remaining = sorted(entries, key=lambda x: x["relative_path"].lower())
    unused = {str(x["id"]): x for x in rows}
    matches: list[tuple[dict[str, Any], dict[str, Any], str]] = []

    for entry in list(remaining):
        filename = entry["filename"].lower()
        candidate = next(
            (x for x in unused.values() if PurePosixPath(str(x["relative_path"])).name.lower() == filename),
            None,
        )
        if candidate is None:
            continue
        matches.append((entry, candidate, "sha256+filename"))
        unused.pop(str(candidate["id"]), None)
        remaining.remove(entry)

    if len(remaining) == 1 and len(unused) == 1:
        entry = remaining[0]
        candidate = next(iter(unused.values()))
        matches.append((entry, candidate, "sha256"))

    return matches


def existing_match_paths(store: Any, package: dict[str, Any]) -> set[str]:
    """Plan corpus-to-existing matches without mutating state.

    Matching is deliberately conservative: SHA-256 is mandatory, filename is
    preferred, and SHA-only fallback is allowed only when one unused artifact
    remains for that digest.
    """
    matched: set[str] = set()
    for sha, entries in package["by_sha"].items():
        with store.connect() as c:
            rows = [dict(x) for x in c.execute(
                "SELECT * FROM artifacts WHERE sha256=? ORDER BY CASE status WHEN 'STAGED' THEN 0 WHEN 'APPROVED' THEN 1 ELSE 2 END,created_at,id",
                (sha,),
            ).fetchall()]
        for entry, _candidate, _kind in _match_existing_group(entries, rows):
            matched.add(entry["relative_path"])
    return matched


def reprocess_existing(store: Any, package: dict[str, Any]) -> dict[str, Any]:
    """Use manifest SHA + filename evidence to repair already-staged flattened uploads."""
    from msc_ingest_classifier import classify_artifact
    from msc_ingest_store import utc_now

    affected: set[str] = set()
    matched_paths: set[str] = set()
    reconciled = 0
    for sha, entries in package["by_sha"].items():
        with store.connect() as c:
            rows = [dict(x) for x in c.execute(
                "SELECT * FROM artifacts WHERE sha256=? ORDER BY CASE status WHEN 'STAGED' THEN 0 WHEN 'APPROVED' THEN 1 ELSE 2 END,created_at,id",
                (sha,),
            ).fetchall()]
        for entry, candidate, match_kind in _match_existing_group(entries, rows):
            classification = classify_artifact(entry["relative_path"], hints=entry_hints(entry, package))
            try:
                metadata = json.loads(candidate.get("metadata_json") or "{}")
            except json.JSONDecodeError:
                metadata = {}
            if not isinstance(metadata, dict):
                metadata = {}
            metadata.setdefault("ingest_original_relative_path", candidate["relative_path"])
            metadata.update(entry_metadata(entry, package))
            metadata["corpus"]["match_kind"] = match_kind
            metadata["corpus"]["manifest_sha_verified"] = bool(entry.get("manifest_member"))
            metadata["corpus"]["package_member_verified"] = True
            now = utc_now()
            staged = candidate.get("status") == "STAGED"
            with store.connect() as c:
                if staged:
                    c.execute(
                        """UPDATE artifacts SET relative_path=?,artifact_type=?,domain=?,person_ref=?,confidence=?,proposed_route=?,disposition=?,reason=?,metadata_json=?,updated_at=? WHERE id=?""",
                        (entry["relative_path"], classification.artifact_type, classification.domain, classification.person_ref, classification.confidence,
                         classification.proposed_route, classification.disposition, classification.reason + "; reconciled from verified corpus manifest",
                         json.dumps(metadata, sort_keys=True), now, candidate["id"]),
                    )
                else:
                    c.execute(
                        "UPDATE artifacts SET relative_path=?,metadata_json=?,updated_at=? WHERE id=?",
                        (entry["relative_path"], json.dumps(metadata, sort_keys=True), now, candidate["id"]),
                    )
            store.event(job_id=candidate["job_id"], artifact_id=candidate["id"],
                        event_type="ARTIFACT_CORPUS_RECONCILED" if staged else "ARTIFACT_CORPUS_PROVENANCE_ENRICHED",
                        detail={"project_ref": package["project_ref"], "relative_path": entry["relative_path"], "artifact_class": entry["artifact_class"],
                                "source_tier": entry["source_tier"], "decoder_status": (entry.get("decoder") or {}).get("status"), "match_kind": match_kind,
                                "status_preserved": None if staged else candidate.get("status")})
            affected.add(str(candidate["job_id"]))
            matched_paths.add(entry["relative_path"])
            if staged:
                reconciled += 1
    for job_id in sorted(affected):
        store.reconcile_job(job_id)
    return {"reconciled_artifacts": reconciled, "matched_paths": sorted(matched_paths), "affected_job_ids": sorted(affected),
            "unmatched_entries": len(package.get("all_entries") or package["entries"]) - len(matched_paths)}
