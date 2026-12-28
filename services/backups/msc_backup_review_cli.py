"""Manual, offline review of a bounded backup.sh archive and legacy schema.

Usage: python -m services.backups.msc_backup_review_cli --help
No archive extraction, restore, service control, network or runtime startup.
Only Master-owned stores within the explicitly selected profile are reviewed.
"""
from __future__ import annotations

from services.system.msc_manual_cli import DiagnosticArgumentParser
from contextlib import closing, contextmanager
import gzip
import hashlib
import io
import json
import os
import stat
from pathlib import Path, PurePosixPath
import re
import sys
import sqlite3
import tarfile
import zlib

from services.backups.msc_backup_manifest_review import (
    SCHEMA as BYTE_SCHEMA, MAX_TOTAL_BYTES, MAX_MANIFEST_FIELDS, review_backup_bytes,
    manifest_structure_within_budget, _unique,
)
from services.system.msc_master_migration_preflight import review_historical_snapshot
from services.system.msc_master_ownership import ENTRYPOINTS, STORES
from services.system.msc_local_evidence_labels import labeled_local_evidence
from services.system.msc_master_startup_migrations import _CATALOG

SCHEMA = "MSC-MASTER-BACKUP-ARCHIVE-REVIEW-1.0"
MAX_ARCHIVE_BYTES = 128 * 1024 * 1024
MAX_TAR_BYTES = 128 * 1024 * 1024
MAX_MANIFEST_BYTES = 64 * 1024
MAX_MEMBERS = 20000
SQLITE_PROGRESS_INTERVAL = 1000
SQLITE_PROGRESS_BUDGET = 10000
_SHA = re.compile(r"[0-9a-f]{64}\Z")
_ROOT = re.compile(r"[A-Za-z0-9_-]{1,64}\Z")


class ReviewError(ValueError):
    pass


def _sha(data):
    return hashlib.sha256(data).hexdigest()


def _canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True,
                      allow_nan=False).encode("ascii")


def _bounded_file(path, maximum):
    """Read only the explicitly selected regular input through no-follow handles.

    Walk lexical directory components using directory handles. Do not resolve
    or follow links (including a symlinked parent), and assess the opened
    object, not a prior pathname stat. Hold platforms lacking this capability.
    """
    selected = Path(path)
    if ".." in selected.parts:
        raise ReviewError("ambiguous_input_path")
    absolute = selected.absolute()
    parts = absolute.parts
    if (not absolute.name or len(parts) > 64 or
            os.open not in os.supports_dir_fd or not hasattr(os, "O_NOFOLLOW") or
            not hasattr(os, "O_DIRECTORY") or not hasattr(os, "O_NONBLOCK")):
        raise ReviewError("secure_input_open_unavailable")
    directory = fd = None
    directory_flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
    try:
        directory = os.open(absolute.anchor, directory_flags)
        for part in parts[1:-1]:
            next_directory = os.open(part, directory_flags, dir_fd=directory)
            os.close(directory)
            directory = next_directory
        fd = os.open(absolute.name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK,
                     dir_fd=directory)
        before = os.fstat(fd)
        if not stat.S_ISREG(before.st_mode) or before.st_nlink != 1:
            raise ReviewError("input_not_regular_file")
        if not 1 <= before.st_size <= maximum:
            raise ReviewError("input_size_unavailable")
        with os.fdopen(fd, "rb") as handle:
            fd = None
            data = handle.read(maximum + 1)
            after = os.fstat(handle.fileno())
            identity = lambda i: (i.st_dev, i.st_ino, i.st_size, i.st_mtime_ns, i.st_ctime_ns, i.st_nlink)
            if identity(before) != identity(after) or len(data) != before.st_size:
                raise ReviewError("input_changed_during_read")
        if not 1 <= len(data) <= maximum:
            raise ReviewError("input_size_unavailable")
        return data
    except OSError:
        raise ReviewError("input_handle_unavailable") from None
    finally:
        if fd is not None:
            os.close(fd)
        if directory is not None:
            os.close(directory)


def _required(profile):
    if profile not in ENTRYPOINTS:
        raise ReviewError("invalid_profile")
    owners = ENTRYPOINTS[:ENTRYPOINTS.index(profile) + 1]
    names = tuple(name for owner in owners for name in STORES[owner])
    logical = {name: name.replace(".", "_") for name in names}
    if len(set(logical.values())) != len(names):
        raise ReviewError("ambiguous_store_inventory")
    return logical


class _ExpandedArchiveReader:
    """Count every expanded byte, including unused trailing gzip data."""
    def __init__(self, stream):
        self.stream = stream
        self.count = 0

    def read(self, size):
        if type(size) is not int or size < 0:
            raise ReviewError("invalid_archive_read")
        data = self.stream.read(min(size, MAX_TAR_BYTES-self.count+1))
        self.count += len(data)
        if self.count > MAX_TAR_BYTES:
            raise ReviewError("expanded_archive_too_large")
        return data


@contextmanager
def _stream_archive(archive):
    """Stream gzip/tar through bounded chunks; never stage expanded tar."""
    with gzip.GzipFile(fileobj=io.BytesIO(archive), mode="rb") as compressed:
        bounded = _ExpandedArchiveReader(compressed)
        with tarfile.open(fileobj=bounded, mode="r|", bufsize=65536) as bundle:
            yield bundle
        # tar may finish at its end marker before gzip reaches EOF. Drain only
        # bounded chunks to retain the prior total expansion/CRC guarantees.
        while bounded.read(65536):
            pass


def _review_archive(archive, expected_sha, root, profile, *, _open_bundle=_stream_archive):
    if not _SHA.fullmatch(expected_sha):
        raise ReviewError("invalid_archive_pin")
    if not _ROOT.fullmatch(root):
        raise ReviewError("invalid_archive_root")
    if _sha(archive) != expected_sha:
        raise ReviewError("archive_pin_mismatch")
    logical = _required(profile)
    expected = {f"{root}/master/{name}": store for name, store in logical.items()}
    stores = {}
    sidecars = {f"{root}/master/{name}{suffix}" for name in logical for suffix in ("-wal", "-journal")}
    seen = set()
    total = 0
    ignored = ignored_nonregular = 0
    with _open_bundle(archive) as bundle:
        for i, member in enumerate(bundle):
            if i >= MAX_MEMBERS:
                raise ReviewError("archive_member_budget_exceeded")
            name = member.name
            parts = name.split("/")
            if (not name or name.startswith("/") or "\\" in name or any(ord(ch)<32 or ord(ch)==127 for ch in name)
                    or any(p in ("", ".", "..") for p in parts)
                    or PurePosixPath(name).as_posix() != name or parts[0] != root):
                raise ReviewError("ambiguous_archive_member")
            if name in seen:
                raise ReviewError("duplicate_archive_member")
            seen.add(name)
            ordinary_file = member.type in (tarfile.REGTYPE, tarfile.AREGTYPE) and not member.issparse()
            if name in sidecars and (not ordinary_file or member.size != 0):
                raise ReviewError("unresolved_sqlite_sidecar")
            if (len(parts) == 3 and parts[:2] == [root, "master"]
                    and parts[-1].endswith((".db", ".sqlite3")) and name not in expected):
                raise ReviewError("unexpected_master_store")
            if name not in expected:
                ignored += 1
                if not ordinary_file:
                    ignored_nonregular += 1
                # Never open, interpret, follow links or extract any
                # unselected archive data, including executable-looking text.
                continue
            if not ordinary_file or member.size < 0:
                raise ReviewError("invalid_store_member")
            total += member.size
            if total > MAX_TOTAL_BYTES:
                raise ReviewError("store_byte_budget_exceeded")
            handle = bundle.extractfile(member)
            if handle is None:
                raise ReviewError("store_bytes_unavailable")
            with handle:
                data = handle.read(member.size + 1)
            if len(data) != member.size:
                raise ReviewError("store_bytes_unavailable")
            stores[expected[name]] = data
    if set(stores) != set(logical.values()):
        raise ReviewError("required_master_store_missing")
    byte_manifest = {"schema": BYTE_SCHEMA, "stores": {
        name: {"sha256": _sha(data), "byte_length": len(data)}
        for name, data in stores.items()
    }}
    manifest = {"schema": SCHEMA, "archive_sha256": expected_sha, "root": root,
                "profile": profile, "store_bytes": byte_manifest,
                "scope": "declared_master_stores_only"}
    content_policy = {"schema":"MSC-ARCHIVE-DATA-ONLY-1.0",
                      "selected_regular_store_count":len(stores),
                      "ignored_unselected_members":ignored,
                      "ignored_unselected_nonregular_members":ignored_nonregular,
                      "archive_files_extracted_to_disk":False,
                      "archive_content_execution_supported":False,
                      "unselected_members_opened":False}
    return _canonical(manifest) + b"\n", stores, tuple(logical.values()), byte_manifest, content_policy


def _read_only_imported_snapshot(con, data):
    con.deserialize(data)
    con.execute("PRAGMA trusted_schema=OFF")
    con.execute("PRAGMA query_only=ON")
    if (con.execute("PRAGMA trusted_schema").fetchone() != (0,) or
            con.execute("PRAGMA query_only").fetchone() != (1,)):
        raise ReviewError("imported_snapshot_policy_unavailable")


def _review_sqlite_integrity(stores, required):
    """Review exact pinned standalone database copies; never write or extract.

    Full SQLite integrity_check and foreign_key_check are separate checks.
    Bound total VM work across the archive and redact SQLite diagnostic text.
    Missing/unreadable/exhausted checks are held, not successful.
    """
    remaining = SQLITE_PROGRESS_BUDGET

    def progress():
        nonlocal remaining
        remaining -= 1
        return int(remaining <= 0)

    rows = []
    for name in required:
        row = {"store": name, "integrity_check": "not_checked",
               "foreign_key_check": "not_checked", "status": "held"}
        try:
            data = stores[name]
            if not data.startswith(b"SQLite format 3\x00"):
                row["reason"] = "invalid_sqlite_header"
            elif remaining <= 0:
                row["reason"] = "sqlite_review_budget_exceeded"
            else:
                with closing(sqlite3.connect(":memory:")) as con:
                    _read_only_imported_snapshot(con, data)
                    con.set_progress_handler(progress, SQLITE_PROGRESS_INTERVAL)
                    check = con.execute("PRAGMA integrity_check(1)").fetchall()
                    row["integrity_check"] = "ok" if check == [("ok",)] else "violation"
                    if row["integrity_check"] == "ok":
                        violation = con.execute("PRAGMA foreign_key_check").fetchone()
                        row["foreign_key_check"] = "ok" if violation is None else "violation"
                    if row["integrity_check"] == row["foreign_key_check"] == "ok":
                        row["status"] = "passed"
                    else:
                        row["reason"] = "sqlite_integrity_violation"
        except (sqlite3.Error, AttributeError, ValueError, OverflowError):
            row["reason"] = ("sqlite_review_budget_exceeded" if remaining <= 0
                             else "sqlite_review_unavailable")
        rows.append(row)
    return {"status": "passed" if all(r["status"] == "passed" for r in rows) else "held",
            "stores": rows, "supplied_snapshot_only": True, "read_only": True,
            "live_host_verified": False, "writes_authorized": False}


def _copy_parity(data, copied):
    # SQLite backup can update the destination schema cookie (file format
    # header bytes 40..43). Compare every other byte, and distinguish this
    # explicitly from exact byte equality. Never modify the pinned input.
    exact = copied == data
    cookie_only = (not exact and len(data) == len(copied) and len(data) >= 100
                   and data.startswith(b"SQLite format 3\x00")
                   and copied.startswith(b"SQLite format 3\x00")
                   and memoryview(data)[:40] == memoryview(copied)[:40]
                   and memoryview(data)[44:] == memoryview(copied)[44:])
    return exact, cookie_only


def _rehearse_sqlite_copies(stores, required):
    """Copy previously verified databases into isolated memory targets only.

    Compare serialized bytes against pinned originals, explicitly report a
    destination schema-cookie-only difference, and independently check
    destination integrity. Any other difference is held. No filesystem
    destination is accepted.
    """
    rows = []
    for name in required:
        row = {"store": name, "status": "held", "exact_copy": False}
        try:
            data = stores[name]
            with closing(sqlite3.connect(":memory:")) as source, closing(sqlite3.connect(":memory:")) as target:
                _read_only_imported_snapshot(source, data)
                # The source and target are both private memory-only handles.
                # A finite page budget follows from the bounded archive size.
                source.backup(target)
                copied = target.serialize()
                exact, cookie_only = _copy_parity(data, copied)
                row["exact_copy"] = exact
                row["schema_cookie_only_difference"] = cookie_only
                row["data_and_schema_pages_match"] = exact or cookie_only
                if exact or cookie_only:
                    check = _review_sqlite_integrity({name: copied}, (name,))
                    row["target_integrity"] = check["stores"][0]
                    if check["status"] == "passed":
                        row["status"] = "passed"
                    else:
                        row["reason"] = "target_integrity_held"
                else:
                    row["reason"] = "copy_bytes_differ"
        except (sqlite3.Error, AttributeError, ValueError, OverflowError):
            row["reason"] = "isolated_copy_unavailable"
        rows.append(row)
    return {"status": "passed" if all(r["status"] == "passed" for r in rows) else "held",
            "stores": rows, "destination": "isolated_memory_only",
            "persistent_restore_performed": False, "promotion_supported": False,
            "live_host_verified": False, "writes_authorized": False}


def _receipt(status, reason=None, **extra):
    return {"schema": SCHEMA, "status": status, "reason": reason,
            **labeled_local_evidence("backup_review"),
            "scope": "declared_master_stores_only", "verified_byte_evidence": None,
            "archive_content_execution_supported": False,
            "archive_disk_extraction_supported": False, "restore_authorized": False,
            "restore_performed": False, "live_host_verified": False, **extra}


def main(argv=None, *, stdout=None):
    """Command entrypoint: prepare writes a manifest to stdout, verify a receipt."""
    stdout = sys.stdout if stdout is None else stdout
    parser = DiagnosticArgumentParser(prog="msc-backup-review", description=__doc__)
    parser.add_argument("operation", choices=("prepare", "verify"))
    parser.add_argument("--archive", required=True)
    parser.add_argument("--archive-sha256", required=True, help="independently retained archive digest")
    parser.add_argument("--root", required=True, help="exact archive root directory name")
    parser.add_argument("--profile", choices=ENTRYPOINTS, required=True)
    parser.add_argument("--manifest", help="independently reviewed manifest file for verify")
    parser.add_argument("--manifest-sha256", help="independently retained manifest digest including final newline")
    parser.add_argument("--migration-target", action="append", choices=tuple(_CATALOG),
                        help="optional read-only historical Master schema review after exact byte verification")
    parser.add_argument("--sqlite-integrity", action="store_true",
                        help="check full SQLite and foreign-key integrity of all selected archive stores")
    parser.add_argument("--rehearse-copy", action="store_true",
                        help="rehearse copying into memory only after full SQLite integrity checks")
    parser.add_argument("--preview-restore", action="store_true",
                        help="verify pinned bytes and SQLite integrity; describe isolated memory-only scope without copying")
    args = parser.parse_args(argv)
    def emit(receipt, code):
        stdout.write(_canonical(receipt).decode("ascii") + "\n")
        return code
    try:
        if args.operation == "prepare":
            if args.manifest or args.manifest_sha256 or args.migration_target or args.sqlite_integrity or args.rehearse_copy or args.preview_restore:
                raise ReviewError("prepare_does_not_verify_or_migrate")
        elif (not args.manifest or not args.manifest_sha256
              or not _SHA.fullmatch(args.manifest_sha256)):
            raise ReviewError("independent_manifest_pin_required")
        if args.preview_restore and (args.rehearse_copy or args.migration_target):
            raise ReviewError("restore_preview_must_be_nonselecting")
        if args.rehearse_copy and not args.sqlite_integrity:
            raise ReviewError("copy_rehearsal_requires_sqlite_integrity")
        # Reject invalid independent review input before reading/decompressing
        # a potentially large archive. The later exact generated comparison
        # still binds every byte and store; this is admission only.
        supplied = None
        if args.operation == "verify":
            supplied = _bounded_file(args.manifest, MAX_MANIFEST_BYTES)
            if (_sha(supplied) != args.manifest_sha256 or
                    not manifest_structure_within_budget(supplied, depth_limit=4,
                                                         field_limit=6 + MAX_MANIFEST_FIELDS)):
                raise ReviewError("manifest_or_inventory_mismatch")
            try:
                candidate = json.loads(supplied.decode("ascii"), object_pairs_hook=_unique)
                if (type(candidate) is not dict or set(candidate) !=
                        {"schema", "archive_sha256", "root", "profile", "store_bytes", "scope"}
                        or candidate["schema"] != SCHEMA or candidate["archive_sha256"] != args.archive_sha256
                        or candidate["root"] != args.root or candidate["profile"] != args.profile
                        or candidate["scope"] != "declared_master_stores_only"
                        or type(candidate["store_bytes"]) is not dict
                        or _canonical(candidate) + b"\n" != supplied):
                    raise ValueError("invalid_manifest_shape")
                metadata = candidate["store_bytes"]
                if (set(metadata) != {"schema", "stores"} or metadata["schema"] != BYTE_SCHEMA
                        or type(metadata["stores"]) is not dict
                        or set(metadata["stores"]) != set(_required(args.profile).values())):
                    raise ValueError("invalid_manifest_inventory")
                total = 0
                for entry in metadata["stores"].values():
                    if (type(entry) is not dict or set(entry) != {"sha256", "byte_length"}
                            or type(entry["sha256"]) is not str or not _SHA.fullmatch(entry["sha256"])
                            or type(entry["byte_length"]) is not int
                            or not 0 <= entry["byte_length"] <= MAX_TOTAL_BYTES):
                        raise ValueError("invalid_manifest_entry")
                    total += entry["byte_length"]
                    if total > MAX_TOTAL_BYTES:
                        raise ValueError("manifest_store_budget_exceeded")
            except (ValueError, TypeError, RecursionError, UnicodeError):
                raise ReviewError("manifest_or_inventory_mismatch") from None
        archive = _bounded_file(args.archive, MAX_ARCHIVE_BYTES)
        generated, stores, required, byte_manifest, content_policy = _review_archive(
            archive, args.archive_sha256, args.root, args.profile)
        if args.operation == "prepare":
            stdout.write(generated.decode("ascii"))
            return 0
        if generated != supplied:
            raise ReviewError("manifest_or_inventory_mismatch")
        raw_manifest = _canonical(byte_manifest)
        checked = review_backup_bytes(raw_manifest, expected_manifest_sha256=_sha(raw_manifest),
                                      required_stores=required, stores=stores)
        if checked.get("bytes_verified") is not True:
            raise ReviewError("store_integrity_held")
        # Bind a successful offline byte review to the exact independently
        # pinned archive and reviewed complete inventory. A held verification
        # never obtains this evidence, and this receipt grants no restore.
        evidence = {"schema":"MSC-BACKUP-VERIFIED-BYTES-1.0",
                    "archive_sha256": args.archive_sha256,
                    "reviewed_manifest_sha256": args.manifest_sha256,
                    "store_manifest_sha256": _sha(raw_manifest),
                    "checked_store_count": len(required),
                    "authenticity_verified": False, "restore_authorized": False}
        result = _receipt("verified_supplied_archive", checked_store_count=len(required),
                          bytes_verified=True, authenticity_verified=False, archive_content_policy=content_policy,
                          verified_byte_evidence=evidence)
        if args.sqlite_integrity or args.preview_restore:
            integrity = _review_sqlite_integrity(stores, required)
            result["sqlite_integrity"] = integrity
            if integrity["status"] != "passed":
                result.update(status="held", reason="sqlite_integrity_held")
                return emit(result, 2)
        if args.preview_restore:
            # This is a description of the already supported isolated review
            # scope, not a plan to execute an owner restore. No path, copy,
            # destination selection, migration, or promotion is admitted.
            result["restore_preview"] = {
                "schema": "MSC-BACKUP-RESTORE-PREVIEW-1.0",
                "status": "verified_nonselecting_preview",
                "archive_sha256": evidence["archive_sha256"],
                "reviewed_manifest_sha256": evidence["reviewed_manifest_sha256"],
                "store_manifest_sha256": evidence["store_manifest_sha256"],
                "declared_profile": args.profile,
                "scope": "declared_master_stores_only",
                "store_count": len(required),
                "source_bytes": sum(len(stores[name]) for name in required),
                "sqlite_integrity": "passed",
                "destination": "isolated_memory_only",
                "target_selected": False,
                "persistent_destination_supported": False,
                "copy_performed": False,
                "overwrite_supported": False,
                "restore_authorized": False,
                "live_host_verified": False,
                "owner_acceptance": "pending",
            }
        if args.rehearse_copy:
            rehearsal = _rehearse_sqlite_copies(stores, required)
            result["isolated_copy_rehearsal"] = rehearsal
            if rehearsal["status"] != "passed":
                result.update(status="held", reason="isolated_copy_rehearsal_held")
                return emit(result, 2)
        if args.migration_target:
            preview = review_historical_snapshot(stores["master_db"], tuple(args.migration_target))
            result["migration_preflight"] = preview
            if preview["status"] != "inventory_reviewed":
                result.update(status="held", reason="historical_schema_review_held")
                return emit(result, 2)
        return emit(result, 0)
    except ReviewError as exc:
        return emit(_receipt("held", str(exc), bytes_verified=False), 2)
    except (OSError, EOFError, tarfile.TarError, ValueError, OverflowError, zlib.error):
        return emit(_receipt("held", "archive_or_review_input_unavailable", bytes_verified=False), 2)


if __name__ == "__main__":
    raise SystemExit(main())
