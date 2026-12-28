"""Bounded source-format evidence and ZIP central-directory safety checks."""
from pathlib import PurePosixPath
import re
import stat

PREFIX_BYTES = 512

# These signatures are indicators, not complete format validation.
_SIGNATURES = (
    (b"%PDF-", "pdf"),
    (b"\x89PNG\r\n\x1a\n", "png"),
    (b"\xff\xd8\xff", "jpeg"),
    (b"GIF87a", "gif"), (b"GIF89a", "gif"),
    (b"PK\x03\x04", "zip"), (b"PK\x05\x06", "zip"),
    (b"\x1f\x8b", "gzip"),
    (b"BZh", "bzip2"),
    (b"\xfd7zXZ\x00", "xz"),
    (b"7z\xbc\xaf\x27\x1c", "7z"),
    (b"Rar!\x1a\x07", "rar"),
    (b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1", "ole"),
    (b"\x7fELF", "executable"),
    (b"MZ", "executable"),
)
_EXPECTED = {
    ".pdf": "pdf", ".png": "png", ".jpg": "jpeg", ".jpeg": "jpeg",
    ".gif": "gif", ".zip": "zip", ".docx": "zip", ".xlsx": "zip",
    ".pptx": "zip", ".odt": "zip", ".ods": "zip", ".odp": "zip",
    ".gz": "gzip", ".tgz": "gzip", ".bz2": "bzip2", ".xz": "xz",
    ".7z": "7z", ".rar": "rar",
    ".doc": "ole", ".xls": "ole", ".ppt": "ole",
}
_TEXT_SUFFIXES = frozenset({".txt", ".md", ".csv", ".tsv", ".json", ".jsonl",
    ".ndjson", ".xml", ".yaml", ".yml", ".html", ".htm", ".log", ".py",
    ".js", ".css", ".ini", ".toml", ".sql", ".rst"})


def inspect_format(relative_path, media_type, prefix):
    suffix = PurePosixPath(relative_path.replace("\\", "/")).suffix.lower()
    prefix = prefix[:PREFIX_BYTES]
    signature = next((kind for magic, kind in _SIGNATURES if prefix.startswith(magic)), None)
    expected = _EXPECTED.get(suffix)
    if signature == "executable" or (expected and signature != expected):
        condition = "signature_mismatch"
    elif signature and (suffix in _TEXT_SUFFIXES or media_type.startswith("text/")):
        condition = "signature_mismatch"
    elif suffix in _TEXT_SUFFIXES and b"\x00" in prefix:
        # BOM-marked Unicode text is not treated as binary solely for NULs.
        condition = ("not_verified" if prefix.startswith((b"\xff\xfe", b"\xfe\xff", b"\x00\x00\xfe\xff"))
                     else "signature_mismatch")
    elif not suffix or media_type == "application/octet-stream":
        # Recognized textual extensions can be absent from platform MIME tables.
        condition = "not_verified" if suffix in _TEXT_SUFFIXES else "unknown_format"
    elif expected and signature == expected:
        condition = "signature_consistent"
    elif signature:
        condition = "signature_mismatch"
    else:
        condition = "not_verified"
    return {"schema": "MSC-INGEST-FORMAT-EVIDENCE-1.0", "condition": condition,
            "signature_family": signature, "expected_family": expected,
            "sampled_bytes": len(prefix), "full_content_validated": False}


def safe_relative(name):
    if not isinstance(name, str) or "\x00" in name:
        raise ValueError("invalid archive path")
    name = name.replace("\\", "/")
    if name.startswith("/") or re.match(r"^[A-Za-z]:", name):
        raise ValueError("absolute archive path rejected")
    parts = PurePosixPath(name).parts
    if not parts or ".." in parts:
        raise ValueError("empty or traversal archive path rejected")
    return "/".join(parts)


def inspect_zip_members(infos, *, max_members, max_file_bytes, max_unpacked_bytes):
    """Examine every entry, including directory entries, before any member read."""
    blockers = []
    files = set()
    directories = set()
    explicit_dirs = set()
    unsafe = symlinks = special = oversized = collisions = invalid_sizes = 0
    total = 0
    if len(infos) > max_members:
        return {"blockers":[f"archive member count {len(infos)} exceeds limit {max_members}"],"block_code":"archive_member_limit","unsafe_path_members":0,"symlink_members":0,
                "special_members":0,"oversized_members":0,"path_collisions":0,"invalid_size_members":0,
                "total_unpacked_bytes":0,"inspection_complete":False,
                "remediation":"Owner may split original archive into separately verified packages within configured limits."}
    for info in infos:
        size = int(info.file_size)
        if size < 0 or (info.is_dir() and size != 0):
            invalid_sizes += 1
        total += max(0, size)
        if size > max_file_bytes:
            oversized += 1
        mode = stat.S_IFMT(info.external_attr >> 16)
        if mode == stat.S_IFLNK:
            symlinks += 1
        elif mode not in (0, stat.S_IFREG, stat.S_IFDIR) or (
                mode == stat.S_IFDIR and not info.is_dir()) or (
                mode == stat.S_IFREG and info.is_dir()):
            special += 1
        try:
            original = getattr(info, "orig_filename", info.filename)
            path = safe_relative(original)
        except ValueError:
            unsafe += 1
            continue
        parents = {str(p) for p in PurePosixPath(path).parents if str(p) != "."}
        if parents & files:
            collisions += 1
        if info.is_dir():
            if path in files or path in explicit_dirs:
                collisions += 1
            explicit_dirs.add(path)
            directories.add(path)
        else:
            if path in files or path in directories:
                collisions += 1
            files.add(path)
        directories.update(parents)
    if total > max_unpacked_bytes:
        blockers.append(f"archive unpacked size {total} exceeds limit {max_unpacked_bytes}")
    for count, label in ((unsafe, "unsafe path"), (symlinks, "symlink"),
                         (special, "special file"), (oversized, "per-file limit"),
                         (collisions, "path collision"), (invalid_sizes, "invalid size")):
        if count:
            blockers.append(f"{count} archive member(s): {label}")
    return {"blockers": blockers, "inspection_complete": True, "unsafe_path_members": unsafe,
            "symlink_members": symlinks, "special_members": special,
            "oversized_members": oversized, "path_collisions": collisions,
            "invalid_size_members": invalid_sizes, "total_unpacked_bytes": total}
