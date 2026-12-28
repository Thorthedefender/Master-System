"""Manual, offline syntax-only review of an independently pinned source inventory.

This does not start MSC, evaluate runtime behavior, discover new targets, or
execute selected source. The original static contract gate remains separate.
"""
from __future__ import annotations

import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path, PurePosixPath
import re
import sys
import tempfile
import warnings

from scripts import pr51_static_gate as gate

MAX_FILES = 4000
MAX_MANIFEST_BYTES = 1024 * 1024
MAX_TOTAL_BYTES = 100 * 1024 * 1024
KINDS = {".py": "python", ".json": "json", ".js": "javascript",
         ".cjs": "javascript", ".mjs": "javascript", ".sh": "shell",
         ".ps1": "powershell"}
PATH = re.compile(r"[A-Za-z0-9_.+\-]+(?:/[A-Za-z0-9_.+\-]+)*")
SHA1 = re.compile(r"[0-9a-f]{40}")
SHA256 = re.compile(r"[0-9a-f]{64}")


def parse_manifest(raw, expected_sha256):
    if (type(raw) is not bytes or len(raw) > MAX_MANIFEST_BYTES
            or type(expected_sha256) is not str
            or not SHA256.fullmatch(expected_sha256)
            or hashlib.sha256(raw).hexdigest() != expected_sha256):
        raise ValueError("manifest_pin_invalid")
    rows = json.loads(raw, object_pairs_hook=gate._object,
                      parse_constant=gate._bad_constant)
    if type(rows) is not list or not 1 <= len(rows) <= MAX_FILES:
        raise ValueError("inventory_size_invalid")
    seen = set()
    total = 0
    checked = []
    for row in rows:
        if type(row) is not list or len(row) != 3:
            raise ValueError("inventory_row_invalid")
        name, sha, size = row
        if (type(name) is not str or len(name) > 512 or not PATH.fullmatch(name)
                or any(p in (".", "..") for p in name.split("/"))
                or name.casefold() in seen or PurePosixPath(name).suffix not in KINDS
                or type(sha) is not str or not SHA1.fullmatch(sha)
                or type(size) is not int or not 0 <= size <= gate.MAX_SOURCE_BYTES):
            raise ValueError("inventory_row_invalid")
        seen.add(name.casefold())
        total += size
        if total > MAX_TOTAL_BYTES:
            raise ValueError("inventory_byte_limit")
        checked.append((name, sha, size))
    return tuple(checked)


def checked_source(root, name, sha, size):
    path = root
    for part in name.split("/"):
        path = path / part
        if path.is_symlink():
            raise gate.Held("source_missing_or_invalid")
    if not path.is_file() or path.stat().st_size != size:
        raise gate.Held("source_missing_or_invalid")
    with path.open("rb") as stream:
        b = stream.read(size + 1)
    if (len(b) != size or hashlib.sha1(b"blob " + str(len(b)).encode() + b"\0" + b).hexdigest() != sha):
        raise gate.Held("source_pin_mismatch")
    return b


def review(root, raw, expected_sha256):
    rows = parse_manifest(raw, expected_sha256)
    root = Path(root).resolve(strict=True)
    if not root.is_dir():
        raise ValueError("source_root_invalid")
    results = []
    counts = Counter()
    for name, sha, size in rows:
        kind = KINDS[PurePosixPath(name).suffix]
        status, reason = "passed", "syntax_only"
        try:
            b = checked_source(root, name, sha, size)
            if kind == "python":
                with warnings.catch_warnings():
                    warnings.simplefilter("ignore")
                    compile(b, name, "exec", dont_inherit=True)
            elif kind == "json":
                json.loads(b, object_pairs_hook=gate._object, parse_constant=gate._bad_constant)
                reason = "strict_json_only"
            else:
                # Parsers see a private exact-byte copy, not a mutable source path.
                with tempfile.TemporaryDirectory() as folder:
                    isolated = Path(folder)
                    fixture_name = "source" + PurePosixPath(name).suffix
                    (isolated / fixture_name).write_bytes(b)
                    gate.static_parser(isolated, fixture_name, kind)
                # A changed file during parser observation cannot inherit the pin.
                checked_source(root, name, sha, size)
        except gate.Held as exc:
            status, reason = "held", str(exc)
        except (SyntaxError, UnicodeError, ValueError, OSError):
            status, reason = "failed", "static_validation_failed"
        counts[(kind, status)] += 1
        results.append({"path": name, "blob": sha, "kind": kind,
                        "status": status, "reason": reason})
    totals = {status: sum(v for (k, s), v in counts.items() if s == status)
              for status in ("passed", "held", "failed")}
    return {"schema": "MSC-PR51-STATIC-INVENTORY-1.0",
            "manifest_sha256": expected_sha256,
            "status": "failed" if totals["failed"] else "held" if totals["held"] else "passed",
            "counts": totals,
            "by_kind": {kind: {status: counts[kind, status]
                               for status in totals} for kind in sorted(set(KINDS.values()))},
            "checks": results, "selected_source_executed": False,
            "full_repository_acceptance": False, "runtime_acceptance": False}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--manifest-sha256", required=True)
    args = parser.parse_args(argv)
    try:
        if args.manifest.is_symlink() or not args.manifest.is_file():
            raise ValueError("manifest_unavailable")
        with args.manifest.open("rb") as stream:
            raw = stream.read(MAX_MANIFEST_BYTES + 1)
        report = review(args.root, raw, args.manifest_sha256)
    except (ValueError, OSError):
        print('{"status":"held","reason":"inventory_review_denied"}')
        return 2
    print(json.dumps(report, sort_keys=True, separators=(",", ":")))
    return 0 if report["status"] == "passed" else 2


if __name__ == "__main__":
    sys.exit(main())
