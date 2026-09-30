from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

SCHEMA = "MSC-LT-SOURCE-INVENTORY-LOCK-2.0"
EXPECTED_SWEEP_ID = "LT-FORENSIC-SWEEP-02"
EXPECTED_FILE_COUNT = 569
EXPECTED_IMAGE_COUNT = 373
EXPECTED_NON_IMAGE_COUNT = 196
EXPECTED_UNIQUE_NON_IMAGE_HASHES = 194

DEFAULT_LOCK_PATH = (
    Path(__file__).resolve().parents[2]
    / "docs"
    / "migrations"
    / "source-audit"
    / "LT_FORENSIC_SWEEP_02_SOURCE_INVENTORY_LOCK.json"
)


def _is_image(record: dict[str, Any]) -> bool:
    mime = str(record.get("mime_type") or "").strip().lower()
    if mime.startswith("image/"):
        return True
    path = str(record.get("path") or "").strip().lower()
    return path.endswith(
        (".jpg", ".jpeg", ".png", ".webp", ".gif", ".heic", ".heif")
    )


def canonical_inventory_text(records: list[dict[str, Any]]) -> str:
    normalized: list[dict[str, Any]] = []
    paths: set[str] = set()
    file_ids: set[str] = set()

    for raw in records:
        if not isinstance(raw, dict):
            raise ValueError("source inventory records must be objects")
        path = str(raw.get("path") or "").strip()
        file_id = str(raw.get("file_id") or "").strip()
        if not path.startswith("/Learning Thor/"):
            raise ValueError(f"source inventory path escapes Learning Thor: {path}")
        if path in paths:
            raise ValueError(f"duplicate source inventory path: {path}")
        paths.add(path)
        if not file_id:
            raise ValueError(f"source inventory record lacks file_id: {path}")
        if file_id in file_ids:
            raise ValueError(f"duplicate source inventory file_id: {file_id}")
        file_ids.add(file_id)
        size = raw.get("size_bytes")
        if size is None or int(size) < 0:
            raise ValueError(f"invalid source inventory size for {path}")
        normalized.append(
            {
                "path": path,
                "file_id": file_id,
                "library_file_id": str(
                    raw.get("library_file_id") or ""
                ).strip(),
                "version_id": str(raw.get("version_id") or "").strip(),
                "mime_type": str(raw.get("mime_type") or "").strip(),
                "size_bytes": int(size),
                "modified_at": str(raw.get("modified_at") or "").strip(),
                "model_generated": bool(raw.get("model_generated")),
            }
        )

    lines = []
    for record in sorted(normalized, key=lambda item: item["path"]):
        lines.append(
            "\t".join(
                [
                    record["path"],
                    record["file_id"],
                    record["library_file_id"],
                    record["version_id"],
                    record["mime_type"],
                    str(record["size_bytes"]),
                    record["modified_at"],
                    "1" if record["model_generated"] else "0",
                ]
            )
        )
    return "\n".join(lines) + "\n"


def inventory_identity_sha256(records: list[dict[str, Any]]) -> str:
    return hashlib.sha256(
        canonical_inventory_text(records).encode("utf-8")
    ).hexdigest()


def validate_source_inventory_lock(
    payload: dict[str, Any],
) -> dict[str, Any]:
    if not isinstance(payload, dict):
        raise ValueError("source inventory lock must be an object")
    if payload.get("schema") != SCHEMA:
        raise ValueError("unexpected Learning Thor source inventory schema")
    if payload.get("source_project") != "Learning Thor":
        raise ValueError("source inventory lock is not for Learning Thor")
    if payload.get("sweep_id") != EXPECTED_SWEEP_ID:
        raise ValueError("source inventory lock is not Sweep 02")

    records = payload.get("records")
    if not isinstance(records, list):
        raise ValueError("source inventory lock lacks records")

    digest = inventory_identity_sha256(records)
    lock = payload.get("identity_lock")
    if not isinstance(lock, dict):
        raise ValueError("source inventory lock lacks identity_lock")
    expected_digest = str(lock.get("digest") or "").strip().lower()
    if digest != expected_digest:
        raise ValueError(
            "Learning Thor source inventory identity digest mismatch"
        )

    image_count = sum(1 for record in records if _is_image(record))
    non_image_count = len(records) - image_count
    if len(records) != EXPECTED_FILE_COUNT:
        raise ValueError(
            f"Learning Thor source inventory count drift: "
            f"{len(records)} != {EXPECTED_FILE_COUNT}"
        )
    if image_count != EXPECTED_IMAGE_COUNT:
        raise ValueError(
            f"Learning Thor image inventory count drift: "
            f"{image_count} != {EXPECTED_IMAGE_COUNT}"
        )
    if non_image_count != EXPECTED_NON_IMAGE_COUNT:
        raise ValueError(
            f"Learning Thor non-image inventory count drift: "
            f"{non_image_count} != {EXPECTED_NON_IMAGE_COUNT}"
        )

    surface = payload.get("source_surface")
    if not isinstance(surface, dict):
        raise ValueError("source inventory lock lacks source_surface")
    if int(surface.get("file_count") or -1) != len(records):
        raise ValueError("source_surface file count does not match records")
    if int(surface.get("screenshot_or_image_count") or -1) != image_count:
        raise ValueError("source_surface image count does not match records")
    if int(surface.get("non_image_count") or -1) != non_image_count:
        raise ValueError("source_surface non-image count does not match records")
    duplicate_path_count = surface.get("duplicate_path_count")
    if duplicate_path_count is None or int(duplicate_path_count) != 0:
        raise ValueError("Learning Thor source inventory contains duplicate paths")

    byte_hash = payload.get("byte_hash_evidence")
    if not isinstance(byte_hash, dict):
        raise ValueError("source inventory lock lacks byte_hash_evidence")
    if (
        int(byte_hash.get("non_image_files_materialized_by_sweep02") or -1)
        != EXPECTED_NON_IMAGE_COUNT
    ):
        raise ValueError("Sweep 02 non-image materialization count drift")
    if (
        int(byte_hash.get("unique_non_image_sha256_count") or -1)
        != EXPECTED_UNIQUE_NON_IMAGE_HASHES
    ):
        raise ValueError("Sweep 02 unique non-image SHA-256 count drift")
    if byte_hash.get(
        "screenshot_content_hashes_independently_recomputed_in_transaction_317"
    ) is not False:
        raise ValueError(
            "transaction 317 must not claim uncomputed screenshot hashes"
        )

    boundary = payload.get("completeness_boundary")
    if not isinstance(boundary, dict):
        raise ValueError("source inventory lock lacks completeness_boundary")
    if boundary.get(
        "older_package_manifest_is_current_completeness_boundary"
    ) is not False:
        raise ValueError(
            "older Learning Thor package manifest cannot be the current "
            "Sweep 02 completeness boundary"
        )
    if boundary.get("raw_project_chat_enumeration_complete") is not False:
        raise ValueError("raw Project-chat coverage limitation must remain visible")
    if boundary.get("historical_2025_raw_pixels_complete") is not False:
        raise ValueError(
            "historical 2025 raw-pixel limitation must remain visible"
        )

    return {
        "ok": True,
        "schema": SCHEMA,
        "sweep_id": EXPECTED_SWEEP_ID,
        "file_count": len(records),
        "image_count": image_count,
        "non_image_count": non_image_count,
        "unique_non_image_sha256_count": int(
            byte_hash["unique_non_image_sha256_count"]
        ),
        "identity_sha256": digest,
        "content_hash_scope_complete": False,
        "older_package_manifest_is_current_completeness_boundary": False,
    }


def load_source_inventory_lock(
    path: str | Path = DEFAULT_LOCK_PATH,
) -> dict[str, Any]:
    payload = json.loads(Path(path).read_text(encoding="utf-8"))
    validate_source_inventory_lock(payload)
    return payload
