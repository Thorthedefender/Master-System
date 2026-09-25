"""Explicit mapping translators for legacy Human Identity source data.

Translation is a read-only preview step. It never creates migration plans or
writes authoritative state. Unknown source schemas are not guessed: the owner
must provide a mapping that names the source table/list and fields.
"""
from __future__ import annotations

import json
import sqlite3
import urllib.parse
from pathlib import Path
from typing import Any

from services.migrations.msc_migration_store import (
    IDENTITY_BUNDLE_SCHEMA,
    bundle_sha256,
    validate_identity_bundle,
)
from services.migrations.msc_source_discovery import MigrationSourceDiscovery


SCHEMA = "MSC-MIGRATION-TRANSLATION-PREVIEW-1.0"
MODES = {"normalized_identity_bundle", "json_people_list", "sqlite_people_table"}


def _field_name(mapping: dict[str, Any], key: str, *, required: bool = False) -> str | None:
    raw = mapping.get(key)
    if raw is None:
        if required:
            raise ValueError(f"{key} is required")
        return None
    value = str(raw).strip()
    if required and not value:
        raise ValueError(f"{key} is required")
    return value or None


def _clean_assertion_fields(mapping: dict[str, Any]) -> list[dict[str, Any]]:
    raw = mapping.get("assertion_fields") or []
    if not isinstance(raw, list):
        raise ValueError("assertion_fields must be an array")
    result = []
    for index, item in enumerate(raw):
        if not isinstance(item, dict):
            raise ValueError(f"assertion_fields[{index}] must be an object")
        field = str(item.get("field") or "").strip()
        subject_key = str(item.get("subject_key") or "").strip()
        if not field or not subject_key:
            raise ValueError(f"assertion_fields[{index}] requires field and subject_key")
        result.append({
            "field": field,
            "subject_key": subject_key,
            "evidence_class": str(item.get("evidence_class") or "documented_sourced").strip().lower(),
            "source_actor": str(item.get("source_actor") or "migration").strip(),
            "confidence": float(item.get("confidence", 0.8)),
        })
    return result


def _role_value(row: dict[str, Any], mapping: dict[str, Any]) -> str:
    default_role = str(mapping.get("default_relationship_role") or "household_member").strip().lower()
    role_field = _field_name(mapping, "relationship_role_field")
    if not role_field:
        return default_role
    raw = row.get(role_field)
    if raw is None or not str(raw).strip():
        return default_role
    value = str(raw).strip().lower()
    role_map = mapping.get("relationship_role_map") or {}
    if role_map and not isinstance(role_map, dict):
        raise ValueError("relationship_role_map must be an object")
    return str(role_map.get(value, value)).strip().lower()


def _normalize_rows(
    rows: list[dict[str, Any]],
    *,
    source_id: str,
    source_label: str,
    mapping: dict[str, Any],
    truncated: bool,
) -> dict[str, Any]:
    display_field = _field_name(mapping, "display_name_field", required=True)
    person_id_field = _field_name(mapping, "person_id_field")
    assertions = _clean_assertion_fields(mapping)
    people = []
    skipped = []

    for index, row in enumerate(rows):
        display_raw = row.get(display_field)
        display_name = "" if display_raw is None else str(display_raw).strip()
        if not display_name:
            skipped.append({"row_index": index, "reason": "missing_display_name"})
            continue
        person_id = None
        if person_id_field:
            raw_id = row.get(person_id_field)
            if raw_id is not None and str(raw_id).strip():
                person_id = str(raw_id).strip()

        person_assertions = []
        for rule in assertions:
            if rule["field"] not in row:
                continue
            value = row.get(rule["field"])
            if value is None or value == "":
                continue
            person_assertions.append({
                "subject_key": rule["subject_key"],
                "value": value,
                "evidence_class": rule["evidence_class"],
                "source_actor": rule["source_actor"],
                "source_ref": f"migration-source:{source_id}:row:{index}:field:{rule['field']}",
                "confidence": rule["confidence"],
            })

        people.append({
            "person_id": person_id,
            "display_name": display_name,
            "relationship_role": _role_value(row, mapping),
            "assertions": person_assertions,
        })

    if not people:
        raise ValueError("translation produced no people with a display name")

    bundle = {
        "schema": IDENTITY_BUNDLE_SCHEMA,
        "source": source_label,
        "people": people,
        "metadata": {
            "translation_schema": SCHEMA,
            "source_id": source_id,
            "mapping": mapping,
            "rows_seen": len(rows),
            "rows_skipped": len(skipped),
            "source_truncated": bool(truncated),
        },
    }
    validated = validate_identity_bundle(bundle)
    normalized = validated["bundle"]
    return {
        "ok": True,
        "schema": SCHEMA,
        "bundle": normalized,
        "bundle_sha256": bundle_sha256(normalized),
        "summary": {
            **validated["summary"],
            "rows_seen": len(rows),
            "rows_skipped": len(skipped),
            "source_truncated": bool(truncated),
        },
        "skipped": skipped[:250],
        "policy": {
            "preview_only": True,
            "source_read_only": True,
            "mapping_explicit": True,
            "schema_guessing": False,
            "migration_plan_created": False,
            "authoritative_writes": False,
        },
    }


class IdentitySourceTranslator:
    def __init__(self, discovery: MigrationSourceDiscovery):
        self.discovery = discovery

    def _resolve(self, source_id: str) -> tuple[Path, dict[str, Any]]:
        source_id = str(source_id or "").strip()
        if not source_id:
            raise ValueError("source_id is required")
        state = self.discovery.discover(max_files=5000)
        candidate = next((x for x in state["candidates"] if x["source_id"] == source_id), None)
        if candidate is None:
            raise KeyError(source_id)
        root_index = int(candidate["root_index"])
        root = self.discovery.roots[root_index].resolve()
        path = (root / candidate["relative_path"]).resolve()
        if root != path and root not in path.parents:
            raise ValueError("source path escaped configured root")
        if path.is_symlink() or not path.is_file():
            raise ValueError("source is not a regular file")
        return path, candidate

    def translate(self, source_id: str, mapping: dict[str, Any] | None = None) -> dict[str, Any]:
        mapping = mapping if isinstance(mapping, dict) else {}
        path, candidate = self._resolve(source_id)
        inspection = candidate.get("inspection") or {}
        requested_mode = str(mapping.get("mode") or "").strip().lower()

        if candidate["kind"] == "json_export" and inspection.get("normalized_identity_bundle") is True:
            mode = requested_mode or "normalized_identity_bundle"
        else:
            mode = requested_mode
        if mode not in MODES:
            raise ValueError("mapping.mode must be normalized_identity_bundle, json_people_list, or sqlite_people_table")

        if mode == "normalized_identity_bundle":
            if candidate["kind"] != "json_export":
                raise ValueError("normalized_identity_bundle mode requires a JSON source")
            if path.stat().st_size > self.discovery.parse_limit_bytes:
                raise ValueError("JSON source exceeds configured translation parse limit")
            value = json.loads(path.read_text(encoding="utf-8"))
            validated = validate_identity_bundle(value)
            normalized = validated["bundle"]
            return {
                "ok": True,
                "schema": SCHEMA,
                "bundle": normalized,
                "bundle_sha256": bundle_sha256(normalized),
                "summary": {
                    **validated["summary"],
                    "rows_seen": len(normalized["people"]),
                    "rows_skipped": 0,
                    "source_truncated": False,
                },
                "skipped": [],
                "source": {
                    "source_id": source_id,
                    "relative_path": candidate["relative_path"],
                    "kind": candidate["kind"],
                    "sha256": candidate.get("sha256"),
                },
                "policy": {
                    "preview_only": True,
                    "source_read_only": True,
                    "mapping_explicit": True,
                    "schema_guessing": False,
                    "migration_plan_created": False,
                    "authoritative_writes": False,
                },
            }

        row_limit = max(1, min(int(mapping.get("row_limit", 5000)), 10000))
        rows: list[dict[str, Any]]
        truncated = False

        if mode == "json_people_list":
            if candidate["kind"] != "json_export":
                raise ValueError("json_people_list mode requires a JSON source")
            if path.stat().st_size > self.discovery.parse_limit_bytes:
                raise ValueError("JSON source exceeds configured translation parse limit")
            value = json.loads(path.read_text(encoding="utf-8"))
            people_key = _field_name(mapping, "people_key")
            if people_key:
                if not isinstance(value, dict):
                    raise ValueError("people_key requires a top-level JSON object")
                value = value.get(people_key)
            if not isinstance(value, list):
                raise ValueError("mapped JSON people value must be an array")
            if any(not isinstance(item, dict) for item in value[: row_limit + 1]):
                raise ValueError("mapped JSON people array must contain objects")
            truncated = len(value) > row_limit
            rows = [dict(item) for item in value[:row_limit]]

        elif mode == "sqlite_people_table":
            if candidate["kind"] != "sqlite_database":
                raise ValueError("sqlite_people_table mode requires a SQLite source")
            table = _field_name(mapping, "table", required=True)
            schema_tables = set((inspection.get("tables") or []))
            if table not in schema_tables:
                raise ValueError("mapped SQLite table was not present in discovery schema")
            columns = set(((inspection.get("columns") or {}).get(table) or []))
            required_fields = {
                _field_name(mapping, "display_name_field", required=True),
                _field_name(mapping, "person_id_field"),
                _field_name(mapping, "relationship_role_field"),
            }
            required_fields.update(rule["field"] for rule in _clean_assertion_fields(mapping))
            missing = sorted(x for x in required_fields if x and x not in columns)
            if missing:
                raise ValueError("mapped SQLite columns do not exist: " + ", ".join(missing))
            escaped = table.replace('"', '""')
            selected_columns = sorted(x for x in required_fields if x)
            quoted_columns = ", ".join('"' + x.replace('"', '""') + '"' for x in selected_columns)
            uri = "file:" + urllib.parse.quote(str(path), safe="/") + "?mode=ro&immutable=1"
            connection = sqlite3.connect(uri, uri=True)
            connection.row_factory = sqlite3.Row
            try:
                fetched = connection.execute(
                    f'SELECT {quoted_columns} FROM "{escaped}" LIMIT ?', (row_limit + 1,)
                ).fetchall()
            finally:
                connection.close()
            truncated = len(fetched) > row_limit
            rows = [dict(row) for row in fetched[:row_limit]]

        else:
            raise ValueError("unsupported translation mode")

        preview = _normalize_rows(
            rows,
            source_id=source_id,
            source_label=f"{mode}:{candidate['relative_path']}",
            mapping=mapping,
            truncated=truncated,
        )
        preview["source"] = {
            "source_id": source_id,
            "relative_path": candidate["relative_path"],
            "kind": candidate["kind"],
            "sha256": candidate.get("sha256"),
        }
        return preview
