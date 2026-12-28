from __future__ import annotations

import json
import hashlib
import threading
from functools import wraps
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
_BATCH_LOCK = threading.RLock()
_MAX_CHUNK = 8 * 1024 * 1024


def _serialized(fn):
    @wraps(fn)
    def locked(*args, **kwargs):
        with _BATCH_LOCK:
            return fn(*args, **kwargs)
    return locked


def _sync_dir(path):
    fd = os.open(path, os.O_RDONLY | getattr(os, "O_DIRECTORY", 0))
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def _sha_file(path):
    digest = hashlib.sha256()
    with path.open("rb") as src:
        for chunk in iter(lambda: src.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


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
    with temp.open("w", encoding="utf-8") as out:
        json.dump(data, out, indent=2, sort_keys=True)
        out.flush()
        os.fsync(out.fileno())
    os.replace(temp, target)
    _sync_dir(root)


@_serialized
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
        if not root.is_dir() or root.is_symlink() or not _BATCH_ID_RE.fullmatch(root.name):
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
        if now_value - last_activity > ttl and metadata.get("state") in {"RECEIVING", "FINALIZED"}:
            # FINALIZING/FAILED_FINALIZE may contain the only retryable original.
            # Never remove an ambiguous or active session automatically.
            try:
                shutil.rmtree(root)
                removed.append(root.name)
            except OSError:
                kept.append(root.name)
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
    if root.is_symlink() or target.is_symlink() or not target.is_file():
        raise UploadError("folder batch not found")
    try:
        data = json.loads(target.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise UploadError("folder batch metadata is invalid") from exc
    if not isinstance(data, dict) or data.get("batch_id") != batch_id:
        raise UploadError("folder batch metadata does not match request")
    ttl = max(3600, int(os.getenv("MSC_INGEST_FOLDER_BATCH_TTL_SECONDS", "86400")))
    if data.get("state") == "RECEIVING" and time.time() - float(data.get("updated_at_epoch", data.get("created_at_epoch", 0))) > ttl:
        raise UploadError("folder_batch_expired")
    return root, data


@_serialized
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


@_serialized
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
            out.flush()
            os.fsync(out.fileno())
        os.replace(partial, target)
        _sync_dir(target.parent)
        return written
    finally:
        partial.unlink(missing_ok=True)


@_serialized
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

    if safe_relative_path in metadata.get("resumable", {}):
        raise UploadError("resumable upload already exists for path")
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


@_serialized
def receive_resumable_chunk(runtime, stream, *, batch_id, relative_path, offset, total_bytes,
                            content_length, expected_sha256, prefix_sha256, chunk_sha256):
    """Explicit chunk protocol; immutable digest/size and verified committed prefix."""
    root, metadata = _read_batch_meta(runtime, batch_id)
    if metadata.get("state") != "RECEIVING":
        raise UploadError("folder batch is not accepting files")
    rel = _safe_relative_upload_path(relative_path, "")
    if not rel or rel != relative_path:
        raise UploadError("resumable path must be canonical")
    if any(type(x) is not int for x in (offset,total_bytes,content_length)) or not 0 <= offset <= total_bytes:
        raise UploadError("invalid upload offset")
    if not 0 < content_length <= _MAX_CHUNK or offset+content_length > total_bytes:
        raise UploadError("invalid chunk length")
    if not 0 < total_bytes <= min(int(runtime.MAX_FILE_BYTES), int(metadata["expected_bytes"])):
        raise UploadTooLarge("resumable file exceeds declared limit")
    for digest in (expected_sha256,prefix_sha256,chunk_sha256):
        if not isinstance(digest,str) or not re.fullmatch(r"[a-f0-9]{64}",digest):
            raise UploadError("invalid upload digest")
    sessions = metadata.setdefault("resumable",{})
    target = root / "files" / rel
    work = root / "resume" / hashlib.sha256(rel.encode()).hexdigest()
    work.parent.mkdir(parents=True,exist_ok=True)
    entry = sessions.get(rel)
    if entry is None:
        if offset != 0 or target.exists() or len(sessions) >= int(metadata["expected_files"]):
            raise UploadError("resume session conflict")
        if sum(int(x["total_bytes"]) for x in sessions.values()) + total_bytes > int(metadata["expected_bytes"]):
            raise UploadTooLarge("resumable batch byte budget exceeded")
        entry = {"offset":0,"total_bytes":total_bytes,"sha256":expected_sha256,
                 "prefix_sha256":hashlib.sha256(b"").hexdigest(),"complete":False}
        sessions[rel] = entry
        _write_batch_meta(root,metadata)
    if entry["sha256"] != expected_sha256 or entry["total_bytes"] != total_bytes:
        raise UploadError("resume identity conflict")
    # A crash after publication but before metadata completion is recoverable.
    if target.is_file() and not target.is_symlink() and target.stat().st_size==total_bytes and _sha_file(target)==expected_sha256:
        entry.update(offset=total_bytes,prefix_sha256=expected_sha256,complete=True)
        _write_batch_meta(root,metadata)
        return {"received":True,"offset":total_bytes,"prefix_sha256":expected_sha256,"complete":True,"replayed":True}
    if entry["complete"]:
        raise UploadError("completed upload failed integrity check")
    if offset != entry["offset"] or prefix_sha256 != entry["prefix_sha256"]:
        return {"received":False,"offset":entry["offset"],"prefix_sha256":entry["prefix_sha256"],"complete":False,"error":"resume_offset_or_prefix_conflict"}
    if shutil.disk_usage(work.parent).free < content_length:
        raise UploadStorageInsufficient("insufficient chunk storage")
    if work.is_symlink() or target.is_symlink() or root.is_symlink():
        raise UploadError("unsafe resumable path")
    target.resolve().relative_to((root/"files").resolve())
    with work.open("a+b") as file:
        file.seek(0,os.SEEK_END)
        if file.tell() < offset:
            raise UploadError("committed prefix missing")
        file.truncate(offset)
        file.seek(0)
        digest=hashlib.sha256()
        for part in iter(lambda:file.read(1024*1024),b""):
            digest.update(part)
        if digest.hexdigest()!=prefix_sha256:
            raise UploadError("committed prefix checksum mismatch")
        chunk=bytearray()
        while len(chunk)<content_length:
            part=stream.read(content_length-len(chunk))
            if not part:
                raise UploadError("interrupted chunk")
            chunk.extend(part)
        if hashlib.sha256(chunk).hexdigest()!=chunk_sha256:
            raise UploadError("chunk checksum mismatch")
        file.seek(offset)
        file.write(chunk)
        file.flush()
        os.fsync(file.fileno())
        digest.update(chunk)
    new_offset=offset+content_length
    actual=digest.hexdigest()
    if new_offset==total_bytes:
        if actual!=expected_sha256:
            with work.open("r+b") as file:
                file.truncate(offset)
                file.flush()
                os.fsync(file.fileno())
            raise UploadError("full upload checksum mismatch")
        target.parent.mkdir(parents=True,exist_ok=True)
        os.replace(work,target)
        _sync_dir(target.parent)
    entry.update(offset=new_offset,prefix_sha256=actual,complete=new_offset==total_bytes)
    _write_batch_meta(root,metadata)
    return {"received":True,"offset":new_offset,"prefix_sha256":actual,"complete":entry["complete"],"replayed":False}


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
    downstream_required = int((archive_estimate + 2 * unpacked) * max(1.0, margin))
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


@_serialized
def finalize_folder_batch(runtime: Any, batch_id: str) -> dict[str, Any]:
    root, metadata = _read_batch_meta(runtime, batch_id)
    if metadata.get("state") == "FINALIZED":
        job=runtime.STORE.get_job(metadata["job_id"])
        if job is None:
            raise UploadError("finalized batch receipt has no corresponding job")
        return {"ok":True,"batch_id":batch_id,"job":job,"deduplicated":True}
    # FINALIZING and FAILED_FINALIZE can mean the downstream source was
    # accepted before the local completion receipt became durable. Do not
    # reassemble or repeat an uncertain effect. Preserve all staged bytes
    # and metadata for explicit recovery review, including unknown states.
    if metadata.get("state") != "RECEIVING":
        raise UploadError("folder finalization requires recovery review")
    files_root = root / "files"
    for rel, entry in metadata.get("resumable",{}).items():
        path=files_root/rel
        if not entry.get("complete") or not path.is_file() or path.is_symlink() or _sha_file(path)!=entry["sha256"]:
            raise UploadError("resumable file incomplete or changed")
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

    metadata.update(state="FINALIZED",job_id=job["id"])
    _write_batch_meta(root,metadata)
    # Retain a small durable completion receipt; accepted source lives in ingest storage.
    shutil.rmtree(files_root, ignore_errors=True)
    archive.unlink(missing_ok=True)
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
