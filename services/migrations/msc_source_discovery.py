"""Read-only legacy source discovery for MSC migrations.

Discovery inventories explicitly configured source roots. It never imports,
translates, mutates, or deletes source material. Inspection is deliberately
shallow: file metadata, JSON shape/schema, SQLite table names/columns, and ZIP
member names. Current MSC runtime databases and test/build trees are excluded.
"""
from __future__ import annotations

import datetime
import hashlib
import json
import os
import sqlite3
import urllib.parse
import zipfile
from pathlib import Path
from typing import Any

from services.migrations.msc_migration_read_workers import (
    available_cpu_count, available_memory_bytes, ordered_read_map, read_worker_count,
)


from services.migrations.msc_migration_resource_policy import parse_resource_policy, scheduled_read_map


SCHEMA = "MSC-MIGRATION-SOURCE-DISCOVERY-1.0"
IDENTITY_BUNDLE_SCHEMA = "MSC-IDENTITY-SEED-1.0"
LT_SUMMARY = "04_PACKAGE_SUMMARY.json"
LT_MANIFEST = "01_FILE_MANIFEST.jsonl"
LT_PACKAGE_PREFIX = "MSC-LT-INGEST-"

SUPPORTED_SUFFIXES = {
    ".json", ".jsonl", ".ndjson", ".sqlite", ".sqlite3", ".db", ".zip",
    ".csv", ".txt", ".md",
}
RUNTIME_DB_NAMES = {
    "master.db",
    "human-identity.sqlite3",
    "learning-fabric.sqlite3",
    "medical-node.sqlite3",
    "generation-jobs.sqlite3",
    "migration-plans.sqlite3",
    "ingest.sqlite3",
    "connector.sqlite3",
}
EXCLUDED_PARTS = {
    ".git", ".github", "__pycache__", "node_modules", ".master-runtime",
    "runtime", "update-cache", "update-state", "tests", "test", "fixtures",
}


def _iso_timestamp(epoch: float) -> str:
    return datetime.datetime.fromtimestamp(epoch, datetime.timezone.utc).isoformat()


def _sha256(path: Path, limit_bytes: int) -> tuple[str | None, str]:
    size = path.stat().st_size
    if size > limit_bytes:
        return None, "skipped_size_limit"
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        while True:
            chunk = handle.read(1024 * 1024)
            if not chunk:
                break
            digest.update(chunk)
    return digest.hexdigest(), "complete"


def _json_shape(path: Path, parse_limit_bytes: int) -> dict[str, Any]:
    size = path.stat().st_size
    if size > parse_limit_bytes:
        return {"status": "skipped_size_limit"}
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except UnicodeDecodeError:
        return {"status": "not_utf8"}
    except Exception as exc:
        return {"status": "invalid_json", "detail": str(exc)[:300]}

    shape: dict[str, Any] = {"status": "parsed", "top_level_type": type(value).__name__}
    if isinstance(value, dict):
        keys = sorted(str(k) for k in value.keys())
        shape["keys"] = keys[:80]
        shape["key_count"] = len(keys)
        schema = value.get("schema")
        if isinstance(schema, str):
            shape["schema"] = schema
        people = value.get("people")
        if isinstance(people, list):
            shape["people_count"] = len(people)
        if schema == IDENTITY_BUNDLE_SCHEMA:
            shape["normalized_identity_bundle"] = True
            shape["translation_status"] = "already_normalized"
    elif isinstance(value, list):
        shape["item_count"] = len(value)
        if value and isinstance(value[0], dict):
            shape["sample_keys"] = sorted(str(k) for k in value[0].keys())[:80]
    return shape


def _sqlite_shape(path: Path) -> dict[str, Any]:
    try:
        uri = "file:" + urllib.parse.quote(str(path.resolve()), safe="/") + "?mode=ro&immutable=1"
        connection = sqlite3.connect(uri, uri=True)
        connection.row_factory = sqlite3.Row
        try:
            tables = [
                str(row["name"])
                for row in connection.execute(
                    """
                    SELECT name FROM sqlite_master
                    WHERE type='table' AND name NOT LIKE 'sqlite_%'
                    ORDER BY name
                    LIMIT 100
                    """
                ).fetchall()
            ]
            columns: dict[str, list[str]] = {}
            for table in tables[:30]:
                escaped = table.replace('"', '""')
                columns[table] = [
                    str(row["name"])
                    for row in connection.execute(f'PRAGMA table_info("{escaped}")').fetchall()
                ][:80]
            return {
                "status": "parsed_read_only",
                "tables": tables,
                "table_count": len(tables),
                "columns": columns,
                "row_data_read": False,
            }
        finally:
            connection.close()
    except Exception as exc:
        return {"status": "invalid_or_unreadable_sqlite", "detail": str(exc)[:300]}


def _zip_shape(path: Path, parse_limit_bytes: int) -> dict[str, Any]:
    """Inspect ZIP structure read-only and recognize trusted Learning Thor packages."""
    try:
        with zipfile.ZipFile(path, "r") as archive:
            infos = [info for info in archive.infolist() if not info.is_dir()]
            names = [info.filename for info in infos]
            shape: dict[str, Any] = {
                "status": "parsed_directory_only",
                "member_count": len(names),
                "members": names[:120],
                "contents_extracted": False,
            }

            by_basename: dict[str, list[zipfile.ZipInfo]] = {}
            for info in infos:
                by_basename.setdefault(Path(info.filename).name, []).append(info)
            summaries = sorted(
                by_basename.get(LT_SUMMARY, []),
                key=lambda info: (info.filename.count("/"), len(info.filename), info.filename),
            )
            manifests = sorted(
                by_basename.get(LT_MANIFEST, []),
                key=lambda info: (info.filename.count("/"), len(info.filename), info.filename),
            )
            if not summaries or not manifests:
                return shape

            summary_info = summaries[0]
            manifest_info = manifests[0]
            shape["learning_thor_control_files"] = True
            shape["learning_thor_summary_member"] = summary_info.filename
            shape["learning_thor_manifest_member"] = manifest_info.filename

            if summary_info.file_size > parse_limit_bytes:
                shape["learning_thor_status"] = "summary_size_limit"
                return shape
            try:
                summary = json.loads(archive.read(summary_info).decode("utf-8-sig"))
            except Exception as exc:
                shape["learning_thor_status"] = "invalid_summary"
                shape["learning_thor_detail"] = str(exc)[:300]
                return shape
            if not isinstance(summary, dict):
                shape["learning_thor_status"] = "invalid_summary_shape"
                return shape

            version = str(summary.get("package_version") or "").strip()
            if not version.startswith(LT_PACKAGE_PREFIX):
                shape["learning_thor_status"] = "unsupported_package_version"
                shape["package_version"] = version or None
                return shape

            shape["learning_thor_package"] = True
            shape["learning_thor_status"] = "recognized"
            shape["package_version"] = version
            shape["raw_project_file_count"] = int(summary.get("raw_project_file_count") or 0)
            shape["raw_screenshot_count"] = int(summary.get("raw_screenshot_count") or 0)
            shape["historical_raw_screenshot_pixels_present"] = bool(
                summary.get("historical_raw_screenshot_pixels_present")
            )
            return shape
    except Exception as exc:
        return {"status": "invalid_or_unreadable_zip", "detail": str(exc)[:300]}


def _text_shape(path: Path, parse_limit_bytes: int) -> dict[str, Any]:
    if path.stat().st_size > parse_limit_bytes:
        return {"status": "metadata_only_size_limit"}
    try:
        sample = path.read_text(encoding="utf-8")[:65536]
    except Exception:
        return {"status": "metadata_only"}
    return {
        "status": "sample_profiled",
        "sample_characters": len(sample),
        "sample_lines": 0 if not sample else sample.count("\n") + 1,
        "content_returned": False,
    }


class MigrationSourceDiscovery:
    def __init__(
        self,
        roots: list[Path | str],
        *,
        deny_roots: list[Path | str] | None = None,
        hash_limit_bytes: int = 64 * 1024 * 1024,
        parse_limit_bytes: int = 8 * 1024 * 1024,
        inspection_workers: str | None = None,
        resource_policy_json: str | None = None,
    ):
        self.roots = [Path(x).expanduser() for x in roots]
        self.deny_roots = [Path(x).expanduser().resolve() for x in (deny_roots or [])]
        self.hash_limit_bytes = max(1024, int(hash_limit_bytes))
        self.parse_limit_bytes = max(1024, int(parse_limit_bytes))
        self.inspection_workers = (inspection_workers if inspection_workers is not None
                                   else os.environ.get('MSC_MIGRATION_DISCOVERY_WORKERS', '1')).strip().lower()
        self.resource_policy = parse_resource_policy(resource_policy_json if resource_policy_json is not None
                                                     else os.environ.get('MSC_MIGRATION_RESOURCE_POLICY', ''))

    def _denied(self, path: Path) -> bool:
        try:
            resolved = path.resolve()
        except Exception:
            return True
        for denied in self.deny_roots:
            if resolved == denied or denied in resolved.parents:
                return True
        return False

    @staticmethod
    def _excluded_relative(relative: Path) -> tuple[bool, str | None]:
        lowered = [part.lower() for part in relative.parts]
        if any(part in EXCLUDED_PARTS for part in lowered[:-1]):
            return True, "excluded_path"
        if relative.name.lower() in RUNTIME_DB_NAMES:
            return True, "current_runtime_database"
        if relative.name.lower().startswith("test_") or relative.name.lower().endswith("_test.db"):
            return True, "test_fixture"
        return False, None

    @staticmethod
    def _kind(path: Path) -> str:
        suffix = path.suffix.lower()
        if suffix in {".sqlite", ".sqlite3", ".db"}:
            return "sqlite_database"
        if suffix == ".zip":
            return "zip_archive"
        if suffix == ".json":
            return "json_export"
        if suffix in {".jsonl", ".ndjson"}:
            return "json_lines_export"
        if suffix == ".csv":
            return "csv_export"
        if suffix in {".txt", ".md"}:
            return "text_export"
        return "unknown"

    def _inspect(self, path: Path, kind: str) -> dict[str, Any]:
        if kind == "json_export":
            return _json_shape(path, self.parse_limit_bytes)
        if kind == "sqlite_database":
            return _sqlite_shape(path)
        if kind == "zip_archive":
            return _zip_shape(path, self.parse_limit_bytes)
        return _text_shape(path, self.parse_limit_bytes)

    def _inspect_candidate(self, item: tuple[int, Path, Path, Path]) -> dict[str, Any]:
        root_index, root, relative, path = item
        if path.is_symlink() or root not in path.resolve().parents or self._denied(path) or not path.is_file():
            raise ValueError('migration source changed or escaped root during discovery')
        stat = path.stat()
        digest, hash_status = _sha256(path, self.hash_limit_bytes)
        kind = self._kind(path)
        inspection = self._inspect(path, kind)
        source_id = hashlib.sha256(
            f"{root_index}:{relative.as_posix()}:{stat.st_size}:{stat.st_mtime_ns}".encode("utf-8")
        ).hexdigest()[:24]
        candidate = {
            "source_id": f"migration-source-{source_id}",
            "root_index": root_index,
            "relative_path": relative.as_posix(),
            "kind": kind,
            "size_bytes": stat.st_size,
            "modified_at": _iso_timestamp(stat.st_mtime),
            "sha256": digest,
            "hash_status": hash_status,
            "inspection": inspection,
            "read_only": True,
            "plan_capability": (
                "learning_thor_package"
                if inspection.get("learning_thor_package") is True
                else (
                    "normalized_identity_bundle"
                    if inspection.get("normalized_identity_bundle") is True
                    else "discovery_only"
                )
            ),
        }
        after = path.stat()
        if (path.is_symlink() or root not in path.resolve().parents or self._denied(path)
                or (stat.st_dev, stat.st_ino, stat.st_size, stat.st_mtime_ns)
                != (after.st_dev, after.st_ino, after.st_size, after.st_mtime_ns)):
            raise ValueError('migration source changed during discovery')
        return candidate

    def discover(self, max_files: int = 500) -> dict[str, Any]:
        max_files = max(1, min(int(max_files), 5000))
        pending: list[tuple[int, Path, Path, Path]] = []
        skipped: list[dict[str, Any]] = []
        roots_state: list[dict[str, Any]] = []
        truncated = False

        for root_index, configured_root in enumerate(self.roots):
            root = configured_root.resolve()
            root_state: dict[str, Any] = {
                "index": root_index,
                "configured": str(configured_root),
                "resolved": str(root),
                "exists": root.exists(),
                "read_only_discovery": True,
            }
            if not root.exists():
                root_state["status"] = "missing"
                roots_state.append(root_state)
                continue
            if not root.is_dir():
                root_state["status"] = "not_directory"
                roots_state.append(root_state)
                continue
            if self._denied(root):
                root_state["status"] = "denied_current_runtime"
                roots_state.append(root_state)
                continue

            root_state["status"] = "scanned"
            roots_state.append(root_state)
            for directory, dirnames, filenames in os.walk(root, followlinks=False):
                directory_path = Path(directory)
                dirnames[:] = [
                    name for name in sorted(dirnames)
                    if name.lower() not in EXCLUDED_PARTS
                    and not (directory_path / name).is_symlink()
                ]
                for name in sorted(filenames):
                    if len(pending) >= max_files:
                        truncated = True
                        break
                    path = directory_path / name
                    try:
                        relative = path.relative_to(root)
                    except ValueError:
                        skipped.append({"path": str(path), "reason": "outside_root"})
                        continue
                    excluded, reason = self._excluded_relative(relative)
                    if excluded:
                        skipped.append({"root_index": root_index, "relative_path": str(relative), "reason": reason})
                        continue
                    if path.is_symlink():
                        skipped.append({"root_index": root_index, "relative_path": str(relative), "reason": "symlink"})
                        continue
                    if not path.is_file() or path.suffix.lower() not in SUPPORTED_SUFFIXES:
                        continue
                    if self._denied(path):
                        skipped.append({"root_index": root_index, "relative_path": str(relative), "reason": "denied_current_runtime"})
                        continue

                    pending.append((root_index, root, relative, path))
                if truncated:
                    break
            if truncated:
                break

        bytes_per_worker = 4 * self.parse_limit_bytes + 2 * 1024 * 1024
        decisions = []
        if self.resource_policy is not None:
            candidates, decisions = scheduled_read_map(
                self._inspect_candidate, pending, policy=self.resource_policy,
                clock=lambda: datetime.datetime.now(datetime.timezone.utc),
                cpu_probe=available_cpu_count, memory_probe=available_memory_bytes,
                mapper=ordered_read_map, bytes_per_worker=bytes_per_worker,
            )
            workers = max((row["workers"] for row in decisions), default=0)
        else:
            workers = read_worker_count(
                self.inspection_workers, items=len(pending),
                bytes_per_worker=bytes_per_worker,
                cpu_limit=available_cpu_count(), memory_available=available_memory_bytes(),
            )
            candidates = ordered_read_map(self._inspect_candidate, pending, workers=workers)
        return {
            "ok": True,
            "schema": SCHEMA,
            "roots": roots_state,
            "summary": {
                "roots_configured": len(self.roots),
                "roots_scanned": sum(1 for x in roots_state if x.get("status") == "scanned"),
                "candidates": len(candidates),
                "skipped": len(skipped),
                "truncated": truncated,
                "inspection_workers": workers,
                "scheduled_resource_policy_enabled": self.resource_policy is not None,
                "resource_batch_decisions": decisions,
            },
            "candidates": candidates,
            "skipped": skipped[:250],
            "policy": {
                "read_only": True,
                "automatic_import": False,
                "automatic_translation": False,
                "current_runtime_excluded": True,
                "test_fixtures_excluded": True,
                "symlink_escape_blocked": True,
                "row_data_read_from_sqlite": False,
            },
        }


def roots_from_env(value: str | None, default: str = "/migration-sources") -> list[Path]:
    raw = str(value or "").strip()
    if not raw:
        raw = default
    # Use OS path separator so Windows dev and Linux/Unraid both work.
    return [Path(item.strip()) for item in raw.split(os.pathsep) if item.strip()]
