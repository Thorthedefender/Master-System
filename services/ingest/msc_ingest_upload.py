from __future__ import annotations

import json
import os
import re
import shutil
import time
import uuid
import zipfile
from pathlib import Path
from typing import Any, BinaryIO


class UploadError(ValueError):
    pass


class UploadTooLarge(UploadError):
    pass


class UploadStorageInsufficient(UploadError):
    pass


_BATCH_ID_RE = re.compile(r"^fld_[a-f0-9]{32}$")
_BATCH_META = "batch.json"


def _safe_filename(value: str) -> str:
    raw = str(value or "").strip().replace("\\", "/").split("/")[-1]
    if not raw or raw in {".", ".."}:
        raise UploadError("filename is required")
    stem = Path(raw).stem
    suffix = Path(raw).suffix
    stem = re.sub(r"[^A-Za-z0-9._ -]+", "-", stem).strip(" .-_")[:160] or "upload"
    suffix = re.sub(r"[^A-Za-z0-9.]+", "", suffix)[:24]
    return f"{stem}{suffix}"


def _safe_relative_upload_path(value: str, fallback: str) -> str:
    raw = str(value or "").strip().replace("\\", "/").strip("/")
    if not raw:
        return fallback
    parts = [part for part in raw.split("/") if part not in ("", ".")]
    if not parts or any(part == ".." for part in parts):
        raise UploadError("unsafe relative upload path")
    safe_parts = [_safe_filename(part) for part in parts]
    return "/".join(safe_parts)


def _folder_batch_root(runtime: Any, batch_id: str) -> Path:
    value = str(batch_id or "").strip()
    if not _BATCH_ID_RE.fullmatch(value):
        raise UploadError("invalid folder batch id")
    return runtime.DATA_DIR / "incoming-folder-batches" / value


def _write_batch_meta(root: Path, data: dict[str, Any]) -> None:
    data["updated_at_epoch"] = time.time()
    target = root / _BATCH_META
    temp = root / (_BATCH_META + ".tmp")
    temp.write_text(json.dumps(data, indent=2, sort_keys=True), encoding="utf-8")
    os.replace(temp, target)


def cleanup_stale_folder_batches(
    runtime: Any,
    *,
    now_epoch: float | None = None,
    ttl_seconds: int | None = None,
) -> dict[str, Any]:
    """Remove abandoned folder-upload batches after a bounded retry window."""
    batches_root = runtime.DATA_DIR / "incoming-folder-batches"
    batches_root.mkdir(parents=True, exist_ok=True)
    now_value = float(time.time() if now_epoch is None else now_epoch)
    ttl = int(
        ttl_seconds
        if ttl_seconds is not None
        else os.getenv("MSC_INGEST_FOLDER_BATCH_TTL_SECONDS", "86400")
    )
    ttl = max(3600, ttl)

    removed: list[str] = []
    kept: list[str] = []
    for root in sorted(batches_root.iterdir(), key=lambda path: path.name):
        if not root.is_dir() or not _BATCH_ID_RE.fullmatch(root.name):
            continue
        metadata: dict[str, Any] = {}
        try:
            raw = json.loads((root / _BATCH_META).read_text(encoding="utf-8"))
            if isinstance(raw, dict):
                metadata = raw
        except (OSError, json.JSONDecodeError, UnicodeError):
            metadata = {}
        try:
            fallback_mtime = float(root.stat().st_mtime)
        except OSError:
            continue
        updated = metadata.get("updated_at_epoch")
        created = metadata.get("created_at_epoch")
        try:
            last_activity = float(updated if updated is not None else created)
        except (TypeError, ValueError):
            last_activity = fallback_mtime
        if now_value - last_activity > ttl:
            shutil.rmtree(root, ignore_errors=True)
            removed.append(root.name)
        else:
            kept.append(root.name)

    return {
        "ok": True,
        "removed": removed,
        "removed_count": len(removed),
        "kept_count": len(kept),
        "ttl_seconds": ttl,
    }


def _read_batch_meta(runtime: Any, batch_id: str) -> tuple[Path, dict[str, Any]]:
    root = _folder_batch_root(runtime, batch_id)
    target = root / _BATCH_META
    if not target.is_file():
        raise UploadError("folder batch not found")
    try:
        data = json.loads(target.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise UploadError("folder batch metadata is invalid") from exc
    if not isinstance(data, dict) or data.get("batch_id") != batch_id:
        raise UploadError("folder batch metadata does not match request")
    return root, data


def start_folder_batch(
    runtime: Any,
    *,
    root_name: str,
    expected_files: int,
    expected_bytes: int,
    source_project: str | None = None,
) -> dict[str, Any]:
    expected_files = int(expected_files)
    expected_bytes = int(expected_bytes)
    if expected_files <= 0:
        raise UploadError("folder batch must contain at least one file")
    if expected_bytes <= 0:
        raise UploadError("folder batch must contain at least one byte")
    max_members = int(getattr(runtime, "MAX_ARCHIVE_MEMBERS", 50000))
    max_unpacked = int(getattr(runtime, "MAX_UNPACKED_BYTES", 128 * 1024 * 1024 * 1024))
    if expected_files > max_members:
        raise UploadTooLarge(
            f"folder file count exceeds archive limit: {expected_files} > {max_members}"
        )
    if expected_bytes > max_unpacked:
        raise UploadTooLarge(
            f"folder bytes exceed unpacked limit: {expected_bytes} > {max_unpacked}"
        )

    cleanup_stale_folder_batches(runtime)
    batch_id = "fld_" + uuid.uuid4().hex
    root = _folder_batch_root(runtime, batch_id)
    (root / "files").mkdir(parents=True, exist_ok=False)
    safe_root_name = _safe_filename(root_name or "folder")
    metadata = {
        "schema": "MSC-INGEST-FOLDER-BATCH-1.0",
        "batch_id": batch_id,
        "root_name": safe_root_name,
        "expected_files": expected_files,
        "expected_bytes": expected_bytes,
        "source_project": str(source_project or "").strip()[:200] or None,
        "state": "RECEIVING",
        "created_at_epoch": time.time(),
    }
    _write_batch_meta(root, metadata)
    return {
        "ok": True,
        **metadata,
        "authoritative_write_performed": False,
    }


def abort_folder_batch(runtime: Any, batch_id: str) -> dict[str, Any]:
    root, metadata = _read_batch_meta(runtime, batch_id)
    shutil.rmtree(root, ignore_errors=True)
    return {
        "ok": True,
        "batch_id": batch_id,
        "aborted": True,
        "expected_files": int(metadata.get("expected_files") or 0),
        "authoritative_write_performed": False,
    }


def _write_upload_stream(
    target: Path,
    stream: BinaryIO,
    *,
    content_length: int,
    max_bytes: int,
) -> int:
    if content_length <= 0:
        raise UploadError("empty upload")
    if content_length > max_bytes:
        raise UploadTooLarge(f"upload exceeds limit: {content_length} > {max_bytes}")

    target.parent.mkdir(parents=True, exist_ok=True)
    partial = target.with_name(target.name + ".partial-" + uuid.uuid4().hex)
    remaining = content_length
    written = 0
    try:
        with partial.open("wb") as out:
            while remaining:
                chunk = stream.read(min(1024 * 1024, remaining))
                if not chunk:
                    raise UploadError(
                        f"upload ended early: {written} of {content_length} bytes"
                    )
                out.write(chunk)
                written += len(chunk)
                remaining -= len(chunk)
        os.replace(partial, target)
        return written
    finally:
        partial.unlink(missing_ok=True)


def _receive_folder_batch_file(
    runtime: Any,
    stream: BinaryIO,
    *,
    batch_id: str,
    content_length: int,
    filename: str,
    relative_path: str,
) -> dict[str, Any]:
    safe_name = _safe_filename(filename)
    safe_relative_path = _safe_relative_upload_path(relative_path, safe_name)
    root, metadata = _read_batch_meta(runtime, batch_id)
    if metadata.get("state") != "RECEIVING":
        raise UploadError("folder batch is not accepting files")

    max_bytes = int(os.getenv("MSC_INGEST_MAX_UPLOAD_BYTES", str(runtime.MAX_FILE_BYTES)))
    files_root = (root / "files").resolve()
    target = (files_root / safe_relative_path).resolve()
    if files_root != target and files_root not in target.parents:
        raise UploadError("folder upload path escaped batch storage")

    written = _write_upload_stream(
        target,
        stream,
        content_length=content_length,
        max_bytes=max_bytes,
    )
    _write_batch_meta(root, metadata)
    return {
        "ok": True,
        "batch_id": batch_id,
        "filename": safe_name,
        "relative_path": safe_relative_path,
        "size_bytes": written,
        "received": True,
        "finalized": False,
        "authoritative_write_performed": False,
    }


def _folder_finalize_storage_state(
    runtime: Any,
    root: Path,
    *,
    unpacked_bytes: int,
    member_count: int,
) -> dict[str, Any]:
    """Estimate free space required before duplicating a folder into its ZIP."""
    unpacked = max(0, int(unpacked_bytes))
    members = max(0, int(member_count))
    zip_overhead = max(1024 * 1024, members * 512)
    archive_estimate = unpacked + zip_overhead
    margin = float(getattr(runtime, "PREFLIGHT_STORAGE_MARGIN", 1.1))
    downstream_required = int((archive_estimate + unpacked) * max(1.0, margin))
    required_free = archive_estimate + downstream_required
    usage = shutil.disk_usage(root)
    free = int(usage.free)
    return {
        "free_bytes": free,
        "archive_estimate_bytes": archive_estimate,
        "downstream_required_bytes": downstream_required,
        "required_free_bytes": required_free,
        "sufficient": free >= required_free,
        "margin": margin,
    }


def _deterministic_folder_archive(
    root: Path,
    *,
    root_name: str,
    files: list[Path],
) -> Path:
    archive = root / f"{root_name}.folder.zip"
    temp = archive.with_suffix(archive.suffix + ".tmp")
    temp.unlink(missing_ok=True)
    try:
        with zipfile.ZipFile(temp, "w", allowZip64=True) as zf:
            files_root = (root / "files").resolve()
            for source in files:
                relative = source.resolve().relative_to(files_root).as_posix()
                info = zipfile.ZipInfo(relative, date_time=(1980, 1, 1, 0, 0, 0))
                info.compress_type = zipfile.ZIP_STORED
                info.create_system = 3
                info.external_attr = 0o100644 << 16
                with source.open("rb") as src, zf.open(info, "w", force_zip64=True) as dst:
                    shutil.copyfileobj(src, dst, length=1024 * 1024)
        os.replace(temp, archive)
    finally:
        temp.unlink(missing_ok=True)
    return archive


def finalize_folder_batch(runtime: Any, batch_id: str) -> dict[str, Any]:
    root, metadata = _read_batch_meta(runtime, batch_id)
    files_root = root / "files"
    files = sorted(
        (path for path in files_root.rglob("*") if path.is_file()),
        key=lambda path: path.relative_to(files_root).as_posix().lower(),
    )
    expected_files = int(metadata.get("expected_files") or 0)
    expected_bytes = int(metadata.get("expected_bytes") or 0)
    actual_bytes = sum(int(path.stat().st_size) for path in files)

    if len(files) != expected_files:
        raise UploadError(
            f"folder batch is incomplete: {len(files)} of {expected_files} files received"
        )
    if actual_bytes != expected_bytes:
        raise UploadError(
            f"folder batch byte count mismatch: {actual_bytes} of {expected_bytes} bytes received"
        )

    storage = _folder_finalize_storage_state(
        runtime,
        root,
        unpacked_bytes=actual_bytes,
        member_count=len(files),
    )
    if not storage["sufficient"]:
        raise UploadStorageInsufficient(
            "insufficient ingest storage to assemble folder archive and preserve "
            f"staging/source copies: free={storage['free_bytes']} "
            f"required={storage['required_free_bytes']}"
        )

    metadata["state"] = "FINALIZING"
    metadata["storage_preflight"] = storage
    _write_batch_meta(root, metadata)
    archive = _deterministic_folder_archive(
        root,
        root_name=str(metadata.get("root_name") or "folder"),
        files=files,
    )

    try:
        result = runtime.process_source(
            archive,
            assume_settled=True,
            source_project=metadata.get("source_project"),
        )
        job = result["job"]
        runtime.STORE.event(
            job_id=job["id"],
            event_type="FOLDER_UPLOAD_FINALIZED",
            detail={
                "batch_id": batch_id,
                "root_name": metadata.get("root_name"),
                "file_count": len(files),
                "unpacked_bytes": actual_bytes,
                "assembled_container": archive.name,
                "deduplicated": bool(result["deduplicated"]),
                "authoritative_write_performed": False,
            },
        )
    except Exception:
        metadata["state"] = "FAILED_FINALIZE"
        _write_batch_meta(root, metadata)
        raise

    shutil.rmtree(root, ignore_errors=True)
    return {
        "ok": True,
        "batch_id": batch_id,
        "file_count": len(files),
        "size_bytes": actual_bytes,
        "storage_preflight": storage,
        "deduplicated": bool(result["deduplicated"]),
        "job": job,
        "authoritative_write_performed": False,
    }


def receive_upload(
    runtime: Any,
    stream: BinaryIO,
    *,
    content_length: int,
    filename: str,
    relative_path: str = "",
    batch_id: str = "",
    source_project: str | None = None,
) -> dict[str, Any]:
    """Receive one browser upload into ingest-owned temporary storage.

    Standalone uploads pass immediately through process_source. Folder selections
    may supply a batch_id; those files are retained until finalize_folder_batch
    assembles a deterministic ZIP and sends the whole folder through the exact
    same manifest-aware ingest pipeline as a normal ZIP upload.
    """
    if batch_id:
        return _receive_folder_batch_file(
            runtime,
            stream,
            batch_id=batch_id,
            content_length=content_length,
            filename=filename,
            relative_path=relative_path,
        )

    safe_name = _safe_filename(filename)
    safe_relative_path = _safe_relative_upload_path(relative_path, safe_name)
    max_bytes = int(os.getenv("MSC_INGEST_MAX_UPLOAD_BYTES", str(runtime.MAX_FILE_BYTES)))

    incoming_root = runtime.DATA_DIR / "incoming"
    incoming_root.mkdir(parents=True, exist_ok=True)
    upload_id = "upl_" + uuid.uuid4().hex
    upload_root = incoming_root / upload_id
    upload_root.mkdir(parents=True, exist_ok=False)
    target = upload_root / safe_relative_path

    try:
        written = _write_upload_stream(
            target,
            stream,
            content_length=content_length,
            max_bytes=max_bytes,
        )
        result = runtime.process_source(
            target,
            assume_settled=True,
            relative_path=safe_relative_path,
            source_project=source_project,
        )
        job = result["job"]
        runtime.STORE.event(
            job_id=job["id"],
            event_type="UPLOAD_RECEIVED",
            detail={
                "upload_id": upload_id,
                "filename": safe_name,
                "relative_path": safe_relative_path,
                "size_bytes": written,
                "deduplicated": bool(result["deduplicated"]),
                "authoritative_write_performed": False,
            },
        )
        return {
            "ok": True,
            "upload_id": upload_id,
            "filename": safe_name,
            "relative_path": safe_relative_path,
            "size_bytes": written,
            "deduplicated": bool(result["deduplicated"]),
            "job": job,
            "authoritative_write_performed": False,
        }
    finally:
        shutil.rmtree(upload_root, ignore_errors=True)
