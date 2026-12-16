"""Read-only staged corpus preflight. Not an ingest or acceptance authority."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
from pathlib import Path, PurePosixPath

_HASH = re.compile(r"[0-9a-f]{64}")


def _relative(value, prefix):
    if not isinstance(value, str) or not value.startswith(prefix + "/"):
        raise ValueError("inventory path outside declared source prefix")
    name = value[len(prefix) + 1:]
    parts = name.split("/")
    if any(p in {"", ".", ".."} for p in parts) or "\\" in name or "\x00" in name:
        raise ValueError("unsafe inventory path")
    return PurePosixPath(name).as_posix()


def _identity(stat):
    return (stat.st_dev, stat.st_ino, stat.st_size, stat.st_mtime_ns, stat.st_ctime_ns)


def inspect_staged_corpus(root, inventory, expected_hashes=None, *, prefix="/Learning Thor"):
    """Check immutable staging, using separately supplied hashes; do not generate authority."""
    root = Path(root)
    if root.is_symlink() or not root.is_dir():
        raise ValueError("staging root must be an existing non-symlink directory")
    root = root.resolve(strict=True)
    records = inventory.get("records")
    if not isinstance(records, list) or not records:
        raise ValueError("inventory records required")
    expected = {}
    for index, row in enumerate(records, 1):
        if not isinstance(row, dict):
            raise ValueError("inventory record must be an object")
        rel = _relative(row.get("path"), prefix)
        size = row.get("size_bytes")
        if rel in expected or type(size) is not int or size < 0:
            raise ValueError("duplicate path or invalid declared size")
        expected[rel] = (index, size)
    hashes = {} if expected_hashes is None else expected_hashes
    if not isinstance(hashes, dict) or any(
        key not in expected or not isinstance(value, str) or not _HASH.fullmatch(value)
        for key, value in hashes.items()
    ):
        raise ValueError("invalid independent hash manifest")
    # An exact frozen staging tree must not hide untracked empty directories.
    # Derive the only permitted directory prefixes from locked file paths.
    expected_dirs = set()
    for rel in expected:
        parts = PurePosixPath(rel).parts
        for length in range(1, len(parts)):
            expected_dirs.add(PurePosixPath(*parts[:length]).as_posix())
    actual = set()
    unsafe = []
    unexpected_dirs = []
    scan_errors = []
    for directory, dirs, files in os.walk(root, followlinks=False, onerror=lambda e: scan_errors.append(str(e))):
        base = Path(directory)
        for name in sorted(dirs + files):
            path = base / name
            rel = path.relative_to(root).as_posix()
            if path.is_symlink():
                unsafe.append(rel)
                if name in dirs:
                    dirs.remove(name)
            elif name in dirs:
                if rel not in expected_dirs:
                    unexpected_dirs.append(rel)
            elif name in files:
                if path.is_file():
                    actual.add(rel)
                else:
                    unsafe.append(rel)
    results = []
    for rel, (index, size) in sorted(expected.items(), key=lambda item: item[1][0]):
        path = root / rel
        parts = PurePosixPath(rel).parts
        issue = None
        if any((root.joinpath(*parts[:i])).is_symlink() for i in range(1, len(parts) + 1)):
            issue = "UNSAFE_SYMLINK"
        elif rel not in actual:
            issue = "MISSING_OR_NONREGULAR"
        else:
            try:
                before = path.stat()
                if before.st_size != size:
                    issue = "SIZE_MISMATCH"
                elif rel not in hashes:
                    issue = "INDEPENDENT_HASH_MISSING"
                else:
                    digest = hashlib.sha256()
                    with path.open("rb") as handle:
                        if _identity(os.fstat(handle.fileno())) != _identity(before):
                            raise OSError("file changed before read")
                        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
                            digest.update(chunk)
                        if _identity(os.fstat(handle.fileno())) != _identity(before):
                            raise OSError("file changed during read")
                    if _identity(path.stat()) != _identity(before):
                        raise OSError("file changed after read")
                    if digest.hexdigest() != hashes[rel]:
                        issue = "HASH_MISMATCH"
            except OSError:
                issue = "UNREADABLE_OR_CHANGED"
        results.append({"inventory_record": index, "status": issue or "HASH_MATCH"})
    extras = sorted(actual - set(expected))
    counts = {}
    for row in results:
        status = row["status"]
        counts[status] = counts.get(status, 0) + 1
    passed = (counts.get("HASH_MATCH", 0) == len(records) and not extras
              and not unexpected_dirs and not unsafe and not scan_errors)
    return {
        "schema": "MSC-STAGED-CORPUS-PREFLIGHT-1.0",
        "inventory_records": len(records),
        "expected_hash_records": len(hashes),
        "counts": counts,
        "unexpected_file_count": len(extras),
        "unexpected_directory_count": len(unexpected_dirs),
        "unsafe_entry_count": len(unsafe),
        "scan_error_count": len(scan_errors),
        "all_supplied_hashes_match_exact_inventory": passed,
        "independent_hash_manifest_authority_verified": False,
        "migration_executed": False,
        "acceptance_granted": False,
        "release_authorized": False,
        "records": results,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", required=True)
    parser.add_argument("--inventory", required=True, type=Path)
    parser.add_argument("--hash-manifest", type=Path, help="JSON object: relative path -> independently obtained SHA-256")
    args = parser.parse_args()
    inventory = json.loads(args.inventory.read_text(encoding="utf-8"))
    hashes = json.loads(args.hash_manifest.read_text(encoding="utf-8")) if args.hash_manifest else None
    result = inspect_staged_corpus(args.root, inventory, hashes)
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0 if result["all_supplied_hashes_match_exact_inventory"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
