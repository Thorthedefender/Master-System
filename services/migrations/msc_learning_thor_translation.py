"""Read-only Learning Thor migration translation.

The trusted Learning Thor ingest parser remains the source of truth for package
membership, hashes, routes, and provenance. This module turns that verified
manifest into a hash-locked migration bundle without copying source bytes or
writing authoritative MSC state.
"""
from __future__ import annotations

import hashlib
import json
import zipfile
from collections import Counter
from pathlib import Path
from typing import Any

from services.ingest.msc_ingest_package import parse_learning_thor_package
from services.migrations.msc_migration_store import canonical_json
from services.migrations.msc_learning_thor_project import build_learning_thor_project
from services.migrations.msc_source_discovery import (
    LT_MANIFEST,
    LT_SUMMARY,
    MigrationSourceDiscovery,
)


SCHEMA = "MSC-LEARNING-THOR-MIGRATION-PREVIEW-1.0"
BUNDLE_SCHEMA = "MSC-LEARNING-THOR-MIGRATION-1.0"

PHASES = [
    {
        "phase": "source_verify",
        "label": "Verify corpus",
        "requires": [],
        "gate": "trusted package summary, manifest, member size and SHA declarations",
    },
    {
        "phase": "trusted_ingest",
        "label": "Trusted ingest",
        "requires": ["source_verify"],
        "gate": "all package artifacts accepted by the normal ingest workflow",
    },
    {
        "phase": "native_projection",
        "label": "Native projection",
        "requires": ["trusted_ingest"],
        "gate": "Evidence, Learning provenance, provenance Memory and source observations reconcile",
    },
    {
        "phase": "identity_resolution",
        "label": "Identity resolution",
        "requires": ["native_projection"],
        "gate": "person mentions remain linked to provenance and ambiguous identities remain reviewable",
    },
    {
        "phase": "system_candidate_review",
        "label": "System candidate review",
        "requires": ["native_projection"],
        "gate": "decoder, calibration, engine, config and architecture candidates are represented explicitly",
    },
    {
        "phase": "project_runtime_bindings",
        "label": "Project runtime bindings",
        "requires": ["native_projection"],
        "gate": "Learning Thor engine/service roles bind to MSC-native implementations without cloning a second runtime",
    },
    {
        "phase": "learning_review",
        "label": "Learning review",
        "requires": ["native_projection", "identity_resolution", "project_runtime_bindings"],
        "gate": "semantic learning stays owner-gated and training curation remains separate",
    },
    {
        "phase": "relational_replay",
        "label": "Relational replay",
        "requires": ["identity_resolution", "learning_review"],
        "gate": "accepted historical relational evidence can replay without silently reinferring frozen decisions",
    },
    {
        "phase": "native_runtime_bootstrap",
        "label": "Native runtime bootstrap",
        "requires": [
            "project_runtime_bindings",
            "relational_replay",
        ],
        "gate": "MSC-native V2.2 cold start records a passing run with boot/writeback receipts before migration completion",
    },
    {
        "phase": "acceptance_reconcile",
        "label": "Acceptance reconciliation",
        "requires": [
            "trusted_ingest",
            "native_projection",
            "identity_resolution",
            "system_candidate_review",
            "project_runtime_bindings",
            "learning_review",
            "native_runtime_bootstrap",
        ],
        "gate": "job, artifact, projection, review and delivery counts reconcile end to end",
    },
]


def bundle_sha256(bundle: dict[str, Any]) -> str:
    return hashlib.sha256(canonical_json(bundle).encode("utf-8")).hexdigest()


def _artifact_record(item: dict[str, Any]) -> dict[str, Any]:
    return {
        "relative_path": str(item.get("project_relative_path") or ""),
        "sha256": str(item.get("expected_sha256") or "").lower(),
        "size_bytes": int(item.get("manifest_size_bytes") or 0),
        "artifact_class": str(item.get("artifact_class") or ""),
        "source_tier": str(item.get("source_tier") or ""),
        "event_date_from_path": str(item.get("event_date_from_path") or ""),
        "era": str(item.get("era") or ""),
        "domain": str(item.get("domain") or ""),
        "artifact_type": str(item.get("artifact_type") or ""),
        "destination": str(item.get("destination") or ""),
        "person_ref": item.get("person_ref"),
        "related_person_refs": sorted(
            {str(value) for value in (item.get("related_person_refs") or []) if str(value)}
        ),
        "evidence_credit": str(item.get("evidence_credit") or ""),
        "canonical_reference_paths": sorted(
            {
                str(value)
                for value in (item.get("canonical_reference_paths") or [])
                if str(value)
            }
        ),
    }


def _summary(artifacts: list[dict[str, Any]]) -> dict[str, Any]:
    classes = Counter(item["artifact_class"] for item in artifacts)
    domains = Counter(item["domain"] for item in artifacts)
    destinations = Counter(item["destination"] for item in artifacts)
    eras = Counter(item["era"] for item in artifacts if item["era"])
    dates = sorted({
        item["event_date_from_path"]
        for item in artifacts
        if item.get("event_date_from_path")
    })
    people = Counter()
    canonical_decode = 0
    for item in artifacts:
        for person in item["related_person_refs"]:
            people[person] += 1
        if item["canonical_reference_paths"]:
            canonical_decode += 1
    return {
        "artifacts": len(artifacts),
        "bytes_declared": sum(item["size_bytes"] for item in artifacts),
        "by_artifact_class": dict(sorted(classes.items())),
        "by_domain": dict(sorted(domains.items())),
        "by_destination": dict(sorted(destinations.items())),
        "by_era": dict(sorted(eras.items())),
        "event_date_min": dates[0] if dates else None,
        "event_date_max": dates[-1] if dates else None,
        "dated_artifacts": sum(
            1 for item in artifacts if item.get("event_date_from_path")
        ),
        "related_person_references": dict(sorted(people.items())),
        "artifacts_with_canonical_decode_reference": canonical_decode,
    }


class LearningThorSourceTranslator:
    def __init__(self, discovery: MigrationSourceDiscovery):
        self.discovery = discovery

    def _resolve(self, source_id: str) -> tuple[Path, dict[str, Any]]:
        source_id = str(source_id or "").strip()
        if not source_id:
            raise ValueError("source_id is required")
        state = self.discovery.discover(max_files=5000)
        candidate = next(
            (item for item in state["candidates"] if item["source_id"] == source_id),
            None,
        )
        if candidate is None:
            raise KeyError(source_id)
        if candidate.get("plan_capability") != "learning_thor_package":
            raise ValueError("source is not a recognized Learning Thor package")

        root_index = int(candidate["root_index"])
        root = self.discovery.roots[root_index].resolve()
        path = (root / candidate["relative_path"]).resolve()
        if root != path and root not in path.parents:
            raise ValueError("source path escaped configured root")
        if path.is_symlink() or not path.is_file():
            raise ValueError("source is not a regular file")
        return path, candidate

    def translate(self, source_id: str) -> dict[str, Any]:
        path, candidate = self._resolve(source_id)
        with zipfile.ZipFile(path, "r") as archive:
            by_basename: dict[str, list[zipfile.ZipInfo]] = {}
            for info in archive.infolist():
                if info.is_dir():
                    continue
                by_basename.setdefault(Path(info.filename).name, []).append(info)
            for required in (LT_SUMMARY, LT_MANIFEST):
                matches = sorted(
                    by_basename.get(required, []),
                    key=lambda info: (
                        info.filename.count("/"),
                        len(info.filename),
                        info.filename,
                    ),
                )
                if not matches:
                    raise ValueError(
                        f"Learning Thor package is missing required control file: {required}"
                    )
                if int(matches[0].file_size) > self.discovery.parse_limit_bytes:
                    raise ValueError(
                        f"Learning Thor control file exceeds migration parse limit: {required}"
                    )
            manifest = parse_learning_thor_package(archive)
        if manifest is None:
            raise ValueError("Learning Thor trusted-package parser rejected the source")

        package = manifest.get("package") if isinstance(manifest.get("package"), dict) else {}
        raw_artifacts = [
            item
            for item in (manifest.get("artifacts") or [])
            if str(item.get("artifact_class") or "") != "PACKAGE_CONTROL"
        ]
        artifacts = [_artifact_record(item) for item in raw_artifacts]
        if not artifacts:
            raise ValueError("Learning Thor package contains no migratable artifacts")
        if any(not item["relative_path"] for item in artifacts):
            raise ValueError("Learning Thor artifact inventory contains an empty relative path")
        if len({item["relative_path"] for item in artifacts}) != len(artifacts):
            raise ValueError("Learning Thor artifact inventory contains duplicate relative paths")

        source_sha = candidate.get("sha256")
        source_hash_status = str(candidate.get("hash_status") or "")
        bundle = {
            "schema": BUNDLE_SCHEMA,
            "source": {
                "source_id": source_id,
                "relative_path": candidate["relative_path"],
                "sha256": source_sha,
                "hash_status": source_hash_status,
                "size_bytes": int(candidate.get("size_bytes") or 0),
            },
            "package": {
                "kind": str(package.get("kind") or ""),
                "version": str(package.get("version") or ""),
                "manifest_member": str(package.get("manifest_member") or ""),
                "summary_member": str(package.get("summary_member") or ""),
                "readme_member": package.get("readme_member"),
                "raw_project_file_count": int(package.get("raw_project_file_count") or 0),
                "raw_screenshot_count": int(package.get("raw_screenshot_count") or 0),
                "historical_raw_screenshot_pixels_present": bool(
                    package.get("historical_raw_screenshot_pixels_present")
                ),
            },
            "artifacts": artifacts,
            "project": build_learning_thor_project(artifacts),
            "phases": PHASES,
            "policy": {
                "source_read_only": True,
                "trusted_ingest_parser_authoritative": True,
                "raw_source_bytes_embedded": False,
                "owner_learning_review_required": True,
                "training_review_separate": True,
                "identity_ambiguity_auto_promoted": False,
                "optional_external_handoff_required": False,
                "replay_preserves_accepted_history": True,
            },
        }
        summary = _summary(artifacts)
        expected = int(bundle["package"]["raw_project_file_count"])
        if expected and expected != summary["artifacts"]:
            raise ValueError(
                f"Learning Thor migration inventory mismatch: {summary['artifacts']} != {expected}"
            )

        return {
            "ok": True,
            "schema": SCHEMA,
            "bundle": bundle,
            "bundle_sha256": bundle_sha256(bundle),
            "summary": summary,
            "source": bundle["source"],
            "package": bundle["package"],
            "project": bundle["project"],
            "phases": PHASES,
            "policy": {
                "preview_only": True,
                "source_read_only": True,
                "migration_plan_created": False,
                "authoritative_writes": False,
                "source_hash_complete": source_hash_status == "complete",
            },
        }
