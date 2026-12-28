"""Read-only capacity, permission and source integrity checks."""
import errno
import hashlib
import math
import os
import re
import shutil
import stat
from pathlib import Path

SCHEMA = "MSC-INGEST-SOURCE-INTEGRITY-1.0"


class SourceIntegrityError(ValueError):
    def __init__(self, code):
        self.code = code
        super().__init__(code)


def storage_preflight(targets, *, margin=1.10):
    """Combine required bytes per filesystem, not per directory."""
    if not math.isfinite(margin) or margin < 1:
        raise ValueError("invalid storage margin")
    devices = {}
    errors = []
    for label, path, required in targets:
        try:
            path = Path(path)
            st = path.stat()
            if not stat.S_ISDIR(st.st_mode) or path.is_symlink():
                raise OSError(errno.ENOTDIR,"invalid target")
            if not os.access(path,os.W_OK | os.X_OK):
                errors.append({"target":label,"code":"target_not_writable"})
            usage = shutil.disk_usage(path)
            row = devices.setdefault(st.st_dev,{"required_bytes":0,"free_bytes":int(usage.free),"targets":[]})
            row["required_bytes"] += max(0,int(required))
            row["free_bytes"] = min(row["free_bytes"],int(usage.free))
            row["targets"].append(label)
        except OSError:
            errors.append({"target":label,"code":"target_unavailable"})
    for row in devices.values():
        row["required_with_margin_bytes"] = math.ceil(row["required_bytes"]*margin)
        row["sufficient"] = row["free_bytes"] >= row["required_with_margin_bytes"]
        if not row["sufficient"]:
            errors.append({"targets":row["targets"],"code":"insufficient_storage"})
    return {"schema":"MSC-INGEST-STORAGE-PREFLIGHT-1.0","filesystems":list(devices.values()),
            "blockers":errors,"sufficient":not errors,"reservation_created":False,
            "permission_check":"effective process access; not a write probe"}


def inspect_source(path, expected_sha256, *, expected_size=None, root=None, capture_limit=None):
    """Hash a regular file without following its final symlink; optional bounded bytes.
    Caller must use the returned bytes for inline delivery, not reread the path.
    """
    if not isinstance(expected_sha256,str) or not re.fullmatch(r"[0-9a-fA-F]{64}",expected_sha256):
        raise SourceIntegrityError("invalid_expected_checksum")
    # Size metadata must be exact, nonnegative integer byte counts before
    # any filesystem lookup. Do not coerce ambiguous values into limits.
    if expected_size is not None and (type(expected_size) is not int or expected_size < 0):
        raise SourceIntegrityError("invalid_expected_size")
    if capture_limit is not None and (type(capture_limit) is not int or capture_limit < 0):
        raise SourceIntegrityError("invalid_capture_limit")
    path = Path(path)
    if not str(path) or path.is_symlink():
        raise SourceIntegrityError("unsafe_staged_path")
    try:
        resolved=path.resolve(strict=True)
        if root is not None:
            resolved.relative_to(Path(root).resolve(strict=True))
        flags=os.O_RDONLY | getattr(os,"O_NOFOLLOW",0) | getattr(os,"O_NONBLOCK",0)
        fd=os.open(resolved,flags)
        with os.fdopen(fd,"rb") as stream:
            before=os.fstat(stream.fileno())
            if not stat.S_ISREG(before.st_mode):
                raise SourceIntegrityError("unsafe_staged_path")
            if expected_size is not None and before.st_size!=expected_size:
                raise SourceIntegrityError("source_size_mismatch")
            if capture_limit is not None and before.st_size>capture_limit:
                raise SourceIntegrityError("inline_size_limit")
            digest=hashlib.sha256()
            size=0
            parts=[] if capture_limit is not None else None
            while True:
                chunk=stream.read(1024*1024)
                if not chunk:
                    break
                size+=len(chunk)
                if size>before.st_size or (capture_limit is not None and size>capture_limit):
                    raise SourceIntegrityError("source_changed_during_read")
                digest.update(chunk)
                if parts is not None:
                    parts.append(chunk)
            after=os.fstat(stream.fileno())
            final=resolved.stat()
            sig=lambda s:(s.st_dev,s.st_ino,s.st_size,s.st_mtime_ns,s.st_ctime_ns)
            if sig(before)!=sig(after) or sig(before)!=sig(final) or size!=before.st_size:
                raise SourceIntegrityError("source_changed_during_read")
            if digest.hexdigest()!=expected_sha256.lower():
                raise SourceIntegrityError("source_checksum_mismatch")
            return {"schema":SCHEMA,"status":"verified","size_bytes":size,"sha256":digest.hexdigest(),
                    "substitute_created":False}, b"".join(parts) if parts is not None else None
    except FileNotFoundError as exc:
        raise SourceIntegrityError("staged_file_missing") from exc
    except PermissionError as exc:
        raise SourceIntegrityError("staged_file_unreadable") from exc
    except OSError as exc:
        raise SourceIntegrityError("staged_file_unavailable") from exc
    except ValueError as exc:
        if isinstance(exc,SourceIntegrityError):
            raise
        raise SourceIntegrityError("unsafe_staged_path") from exc
