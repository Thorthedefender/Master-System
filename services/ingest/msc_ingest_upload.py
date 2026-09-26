from __future__ import annotations

import json
import os
import re
import shutil
import time
import uuid
import zipfile
from pathlib import Path, PurePosixPath
from typing import Any, BinaryIO


class UploadError(ValueError):
    pass


class UploadTooLarge(UploadError):
    pass


_FOLDER_ID = re.compile(r"^fld_[0-9a-f]{32}$")


def _safe_relative_path(value: str) -> str:
    supplied = str(value or "").strip().replace("\\", "/")
    if not supplied or supplied.startswith("/") or re.match(r"^[A-Za-z]:/", supplied):
        raise UploadError("relative path is required")
    raw = supplied.strip("/")
    path = PurePosixPath(raw)
    if path.is_absolute():
        raise UploadError("relative path is required")
    parts: list[str] = []
    for part in path.parts:
        if part in {"", "."}:
            continue
        if part == ".." or "\x00" in part:
            raise UploadError("unsafe relative path")
        if len(part.encode("utf-8")) > 255:
            raise UploadError("relative path component is too long")
        parts.append(part)
    if not parts:
        raise UploadError("relative path is required")
    normalized = "/".join(parts)
    if len(normalized.encode("utf-8")) > 2048:
        raise UploadError("relative path is too long")
    return normalized


def _folder_root(runtime: Any, folder_id: str) -> Path:
    if not _FOLDER_ID.fullmatch(str(folder_id or "")):
        raise UploadError("invalid folder upload id")
    return runtime.DATA_DIR / "incoming" / "folders" / folder_id


def cleanup_folder_uploads(runtime: Any, *, ttl_seconds: int | None = None) -> int:
    """Remove abandoned folder-upload sessions; staged/archived ingest data is untouched."""
    ttl = int(ttl_seconds if ttl_seconds is not None else os.getenv("MSC_INGEST_FOLDER_UPLOAD_TTL_SECONDS", "86400"))
    ttl = max(900, ttl)
    parent = runtime.DATA_DIR / "incoming" / "folders"
    if not parent.is_dir():
        return 0
    cutoff = time.time() - ttl
    removed = 0
    for child in parent.iterdir():
        if not child.is_dir() or not _FOLDER_ID.fullmatch(child.name):
            continue
        try:
            if child.stat().st_mtime < cutoff:
                shutil.rmtree(child, ignore_errors=True)
                removed += 1
        except OSError:
            continue
    return removed


def begin_folder_upload(runtime: Any, *, name: str, expected_files: int) -> dict[str, Any]:
    cleanup_folder_uploads(runtime)
    expected = int(expected_files)
    if expected <= 0:
        raise UploadError("folder contains no files")
    max_members = int(getattr(runtime, "MAX_ARCHIVE_MEMBERS", 50000))
    if expected > max_members:
        raise UploadTooLarge(f"folder file count exceeds limit: {expected} > {max_members}")

    folder_id = "fld_" + uuid.uuid4().hex
    root = _folder_root(runtime, folder_id)
    (root / "files").mkdir(parents=True, exist_ok=False)
    safe_name = _safe_filename(name or "folder")
    meta = {
        "folder_id": folder_id,
        "name": safe_name,
        "expected_files": expected,
        "received_files": 0,
        "received_bytes": 0,
    }
    (root / "meta.json").write_text(json.dumps(meta, sort_keys=True), encoding="utf-8")
    return {"ok": True, **meta, "authoritative_write_performed": False}


def _read_folder_meta(root: Path) -> dict[str, Any]:
    try:
        value = json.loads((root / "meta.json").read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise UploadError("folder upload session is unavailable") from exc
    if not isinstance(value, dict):
        raise UploadError("folder upload metadata is invalid")
    return value


def receive_folder_file(
    runtime: Any,
    stream: BinaryIO,
    *,
    content_length: int,
    folder_id: str,
    relative_path: str,
) -> dict[str, Any]:
    root = _folder_root(runtime, folder_id)
    if not root.is_dir():
        raise UploadError("folder upload session not found")
    rel = _safe_relative_path(relative_path)
    max_file = int(getattr(runtime, "MAX_FILE_BYTES", 8 * 1024 * 1024 * 1024))
    if content_length < 0:
        raise UploadError("invalid upload length")
    if content_length > max_file:
        raise UploadTooLarge(f"folder file exceeds limit: {content_length} > {max_file}")

    target = root / "files" / rel
    resolved_files = (root / "files").resolve()
    resolved_target = target.resolve()
    if resolved_files != resolved_target and resolved_files not in resolved_target.parents:
        raise UploadError("folder upload path escaped session root")
    if target.exists():
        raise UploadError("duplicate relative path in folder upload")
    target.parent.mkdir(parents=True, exist_ok=True)

    remaining = content_length
    written = 0
    try:
        with target.open("xb") as out:
            while remaining:
                chunk = stream.read(min(1024 * 1024, remaining))
                if not chunk:
                    raise UploadError(f"upload ended early: {written} of {content_length} bytes")
                out.write(chunk)
                written += len(chunk)
                remaining -= len(chunk)
    except Exception:
        target.unlink(missing_ok=True)
        raise

    meta = _read_folder_meta(root)
    meta["received_files"] = int(meta.get("received_files") or 0) + 1
    meta["received_bytes"] = int(meta.get("received_bytes") or 0) + written
    (root / "meta.json").write_text(json.dumps(meta, sort_keys=True), encoding="utf-8")
    return {
        "ok": True,
        "folder_id": folder_id,
        "relative_path": rel,
        "size_bytes": written,
        "received_files": meta["received_files"],
        "expected_files": int(meta.get("expected_files") or 0),
        "authoritative_write_performed": False,
    }


def _write_deterministic_zip(files_root: Path, target: Path) -> int:
    files = sorted((p for p in files_root.rglob("*") if p.is_file()), key=lambda p: p.relative_to(files_root).as_posix())
    target.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(target, "w", compression=zipfile.ZIP_STORED, allowZip64=True) as archive:
        for source in files:
            rel = _safe_relative_path(source.relative_to(files_root).as_posix())
            info = zipfile.ZipInfo(rel, date_time=(1980, 1, 1, 0, 0, 0))
            info.compress_type = zipfile.ZIP_STORED
            info.create_system = 3
            info.external_attr = 0o100644 << 16
            with source.open("rb") as src, archive.open(info, "w", force_zip64=True) as dst:
                shutil.copyfileobj(src, dst, length=1024 * 1024)
    return len(files)


def finalize_folder_upload(runtime: Any, *, folder_id: str) -> dict[str, Any]:
    root = _folder_root(runtime, folder_id)
    if not root.is_dir():
        raise UploadError("folder upload session not found")
    meta = _read_folder_meta(root)
    expected = int(meta.get("expected_files") or 0)
    files_root = root / "files"
    files = [p for p in files_root.rglob("*") if p.is_file()]
    if len(files) != expected:
        raise UploadError(f"folder upload incomplete: {len(files)} of {expected} files received")
    total = sum(p.stat().st_size for p in files)
    max_unpacked = int(getattr(runtime, "MAX_UNPACKED_BYTES", 128 * 1024 * 1024 * 1024))
    if total > max_unpacked:
        raise UploadTooLarge(f"folder contents exceed unpacked limit: {total} > {max_unpacked}")

    build_root = runtime.DATA_DIR / "incoming" / "folder-builds" / folder_id
    source_name = _safe_filename(str(meta.get("name") or "folder"))
    if not source_name.lower().endswith(".zip"):
        source_name += ".zip"
    source = build_root / source_name
    try:
        count = _write_deterministic_zip(files_root, source)
        result = runtime.process_source(source)
        job = result["job"]
        runtime.STORE.event(
            job_id=job["id"],
            event_type="FOLDER_UPLOAD_RECEIVED",
            detail={
                "folder_id": folder_id,
                "folder_name": meta.get("name"),
                "file_count": count,
                "size_bytes": total,
                "containerized_as": "deterministic-zip",
                "deduplicated": bool(result["deduplicated"]),
                "authoritative_write_performed": False,
            },
        )
        return {
            "ok": True,
            "folder_id": folder_id,
            "folder_name": meta.get("name"),
            "file_count": count,
            "size_bytes": total,
            "deduplicated": bool(result["deduplicated"]),
            "job": job,
            "authoritative_write_performed": False,
        }
    finally:
        shutil.rmtree(root, ignore_errors=True)
        shutil.rmtree(build_root, ignore_errors=True)


def _safe_filename(value: str) -> str:
    raw = str(value or "").strip().replace("\\", "/").split("/")[-1]
    if not raw or raw in {".", ".."}:
        raise UploadError("filename is required")
    stem = Path(raw).stem
    suffix = Path(raw).suffix
    stem = re.sub(r"[^A-Za-z0-9._ -]+", "-", stem).strip(" .-_")[:160] or "upload"
    suffix = re.sub(r"[^A-Za-z0-9.]+", "", suffix)[:24]
    return f"{stem}{suffix}"


def receive_upload(
    runtime: Any,
    stream: BinaryIO,
    *,
    content_length: int,
    filename: str,
) -> dict[str, Any]:
    """Receive one raw browser upload into ingest-owned temporary storage.

    The uploaded source is passed through the exact same process_source path as a
    watched drop-file. It is removed from incoming storage after processing;
    process_source keeps the immutable source archive and staged artifacts.
    """
    safe_name = _safe_filename(filename)
    max_bytes = int(os.getenv("MSC_INGEST_BROWSER_UPLOAD_MAX_BYTES", os.getenv("MSC_INGEST_MAX_UPLOAD_BYTES", str(runtime.MAX_FILE_BYTES))))
    if content_length <= 0:
        raise UploadError("empty upload")
    if content_length > max_bytes:
        raise UploadTooLarge(f"upload exceeds limit: {content_length} > {max_bytes}")

    incoming_root = runtime.DATA_DIR / "incoming"
    incoming_root.mkdir(parents=True, exist_ok=True)
    upload_id = "upl_" + uuid.uuid4().hex
    upload_root = incoming_root / upload_id
    upload_root.mkdir(parents=True, exist_ok=False)
    target = upload_root / safe_name

    remaining = content_length
    written = 0
    try:
        with target.open("wb") as out:
            while remaining:
                chunk = stream.read(min(1024 * 1024, remaining))
                if not chunk:
                    raise UploadError(f"upload ended early: {written} of {content_length} bytes")
                out.write(chunk)
                written += len(chunk)
                remaining -= len(chunk)

        result = runtime.process_source(target)
        job = result["job"]
        runtime.STORE.event(
            job_id=job["id"],
            event_type="UPLOAD_RECEIVED",
            detail={
                "upload_id": upload_id,
                "filename": safe_name,
                "size_bytes": written,
                "deduplicated": bool(result["deduplicated"]),
                "authoritative_write_performed": False,
            },
        )
        return {
            "ok": True,
            "upload_id": upload_id,
            "filename": safe_name,
            "size_bytes": written,
            "deduplicated": bool(result["deduplicated"]),
            "job": job,
            "authoritative_write_performed": False,
        }
    finally:
        shutil.rmtree(upload_root, ignore_errors=True)
