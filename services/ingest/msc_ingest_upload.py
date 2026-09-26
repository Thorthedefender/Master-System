from __future__ import annotations

import os
import re
import shutil
import uuid
from pathlib import Path
from typing import Any, BinaryIO


class UploadError(ValueError):
    pass


class UploadTooLarge(UploadError):
    pass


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


def receive_upload(
    runtime: Any,
    stream: BinaryIO,
    *,
    content_length: int,
    filename: str,
    relative_path: str = "",
) -> dict[str, Any]:
    """Receive one raw browser upload into ingest-owned temporary storage.

    The uploaded source is passed through the exact same process_source path as a
    watched drop-file. It is removed from incoming storage after processing;
    process_source keeps the immutable source archive and staged artifacts.
    """
    safe_name = _safe_filename(filename)
    safe_relative_path = _safe_relative_upload_path(relative_path, safe_name)
    max_bytes = int(os.getenv("MSC_INGEST_MAX_UPLOAD_BYTES", str(runtime.MAX_FILE_BYTES)))
    if content_length <= 0:
        raise UploadError("empty upload")
    if content_length > max_bytes:
        raise UploadTooLarge(f"upload exceeds limit: {content_length} > {max_bytes}")

    incoming_root = runtime.DATA_DIR / "incoming"
    incoming_root.mkdir(parents=True, exist_ok=True)
    upload_id = "upl_" + uuid.uuid4().hex
    upload_root = incoming_root / upload_id
    upload_root.mkdir(parents=True, exist_ok=False)
    target = upload_root / safe_relative_path
    target.parent.mkdir(parents=True, exist_ok=True)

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

        result = runtime.process_source(
            target,
            assume_settled=True,
            relative_path=safe_relative_path,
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
