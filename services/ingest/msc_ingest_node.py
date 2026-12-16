from __future__ import annotations

import hashlib
import json
import os
import shutil
import signal
import stat
import threading
import time
import uuid
import zipfile

import pyzipper
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path, PurePosixPath
from typing import Any, BinaryIO, Optional
from urllib.error import HTTPError
from urllib.parse import parse_qs, urlparse
from urllib.request import Request, urlopen

from msc_ingest_auto import auto_resolve_job
from msc_ingest_classifier import (classify_artifact, parse_manifest_bytes, apply_format_guard,
    ManifestValidationError, MAX_MANIFEST_BYTES, apply_analysis_guard)
from msc_ingest_source_safety import PREFIX_BYTES, inspect_zip_members, safe_relative
from msc_ingest_route_contract import route_trace
from msc_ingest_extraction_coverage import extraction_coverage
from msc_ingest_structural_safety import binary_metadata, decode_text
from msc_ingest_content_analysis import analyze_content
from msc_ingest_integrity import storage_preflight, inspect_source, SourceIntegrityError
from msc_ingest_staging import new_work, mark_work_verified, publish_work, discard_work, cleanup_owned_work, fsync_dir
from functools import wraps
from msc_ingest_package import parse_learning_thor_package, verify_manifest_artifact
from msc_ingest_store import IngestStore
from msc_ingest_secrets import IngestSecretVault
from msc_multimodal_metadata import analyze_artifact, modality_for
from msc_source_tier import assign_source_tier, govern_contextual_telemetry


HOST = os.getenv("MSC_INGEST_HOST", "0.0.0.0")
PORT = int(os.getenv("MSC_INGEST_PORT", "8085"))
DROP_DIR = Path(os.getenv("MSC_INGEST_DROP_DIR", "/drop"))
DATA_DIR = Path(os.getenv("MSC_INGEST_DATA_DIR", "/data"))
STAGE_DIR = DATA_DIR / "staged"
SOURCE_ARCHIVE_DIR = DATA_DIR / "source-archive"
DB_PATH = DATA_DIR / "ingest.sqlite3"

SCAN_SECONDS = max(1.0, float(os.getenv("MSC_INGEST_SCAN_SECONDS", "5")))
SETTLE_SECONDS = max(0.0, float(os.getenv("MSC_INGEST_SETTLE_SECONDS", "3")))
AUTO_SCAN = os.getenv("MSC_INGEST_AUTO_SCAN", "false").strip().lower() in {"1", "true", "yes", "on"}
MAX_FILE_BYTES = int(os.getenv("MSC_INGEST_MAX_FILE_BYTES", str(8 * 1024 * 1024 * 1024)))
MAX_ARCHIVE_MEMBERS = int(os.getenv("MSC_INGEST_MAX_ARCHIVE_MEMBERS", "50000"))
MAX_UNPACKED_BYTES = int(os.getenv("MSC_INGEST_MAX_UNPACKED_BYTES", str(128 * 1024 * 1024 * 1024)))
PREFLIGHT_STORAGE_MARGIN = max(1.0, float(os.getenv("MSC_INGEST_PREFLIGHT_STORAGE_MARGIN", "1.10")))
DECRYPTION_SECRET_TTL = max(30, min(3600, int(os.getenv("MSC_INGEST_DECRYPTION_SECRET_TTL", "900"))))
MASTER_CALLBACK_URL = os.getenv(
    "MSC_INGEST_MASTER_CALLBACK_URL", ""
).strip()
MASTER_CALLBACK_TOKEN = os.getenv(
    "MSC_INGEST_MASTER_CALLBACK_TOKEN", ""
).strip()
PROJECTION_OUTBOX_SECONDS = max(
    1.0,
    float(os.getenv("MSC_INGEST_PROJECTION_OUTBOX_SECONDS", "2")),
)
LEGACY_BOOTSTRAP_BATCH_SIZE = max(
    100,
    min(
        10000,
        int(os.getenv("MSC_INGEST_LEGACY_BOOTSTRAP_BATCH_SIZE", "1000")),
    ),
)
LEGACY_BOOTSTRAP_MAX_BATCHES = max(
    1,
    min(
        5000,
        int(os.getenv("MSC_INGEST_LEGACY_BOOTSTRAP_MAX_BATCHES", "1000")),
    ),
)
LEGACY_RECONCILE_JOB_BATCH_SIZE = max(
    10,
    min(
        500,
        int(os.getenv("MSC_INGEST_LEGACY_RECONCILE_JOB_BATCH_SIZE", "50")),
    ),
)

MANIFEST_NAMES = {"_msc_ingest.json", "msc_ingest.json"}

SCREENSHOT_ARCHIVE_LINK_SCHEMA = "MSC-SCREENSHOT-ARCHIVE-LINK-1.0"
SCREENSHOT_ARTIFACT_CLASSES = {
    "RAW_SCREENSHOT",
    "RAW_SCREENSHOT_CURRENT_RECOVERED",
    "RAW_SCREENSHOT_HISTORICAL_RECOVERED",
}

for directory in (DROP_DIR, DATA_DIR, STAGE_DIR, SOURCE_ARCHIVE_DIR):
    directory.mkdir(parents=True, exist_ok=True)

STORE = IngestStore(DB_PATH)
DECRYPTION_SECRETS = IngestSecretVault(default_ttl=DECRYPTION_SECRET_TTL)
SCAN_LOCK = threading.Lock()
INTAKE_LOCK = threading.RLock()


def serialized_intake(fn):
    @wraps(fn)
    def run(*args, **kwargs):
        with INTAKE_LOCK:
            return fn(*args, **kwargs)
    return run
SCAN_TASK_LOCK = threading.Lock()
SCAN_TASKS: dict[str, dict[str, Any]] = {}
STOP = threading.Event()


def ingest_limits() -> dict[str, Any]:
    return {
        "max_file_bytes": MAX_FILE_BYTES,
        "max_archive_members": MAX_ARCHIVE_MEMBERS,
        "max_unpacked_bytes": MAX_UNPACKED_BYTES,
        "settle_seconds": SETTLE_SECONDS,
        "auto_scan": AUTO_SCAN,
        "preflight_storage_margin": PREFLIGHT_STORAGE_MARGIN,
        "decryption_secret_ttl_seconds": DECRYPTION_SECRET_TTL,
        "decryption_protocols": ["zip-password-zipcrypto", "zip-password-aes"],
        "decryption_secrets_persisted": False,
        "master_projection_callback_configured": bool(
            MASTER_CALLBACK_URL and MASTER_CALLBACK_TOKEN
        ),
        "projection_outbox_poll_seconds": PROJECTION_OUTBOX_SECONDS,
    }


def _eligible_drop_source(source: Path) -> bool:
    if not source.is_file() or source.is_symlink():
        return False
    lower = source.name.lower()
    if lower.startswith(".") or lower.endswith((".partial", ".tmp", ".crdownload")):
        return False
    if lower in MANIFEST_NAMES or lower.endswith(".ingest.json"):
        return False
    return True


def _storage_state(required_bytes: int) -> dict[str, Any]:
    usage = shutil.disk_usage(DATA_DIR)
    required_with_margin = __import__('math').ceil(max(0, required_bytes) * PREFLIGHT_STORAGE_MARGIN)
    return {
        "data_total_bytes": int(usage.total),
        "data_used_bytes": int(usage.used),
        "data_free_bytes": int(usage.free),
        "estimated_required_bytes": int(required_bytes),
        "estimated_required_with_margin_bytes": required_with_margin,
        "margin_multiplier": PREFLIGHT_STORAGE_MARGIN,
        "sufficient": int(usage.free) >= required_with_margin,
    }


def _open_zip(source: Path, password: bytes | None = None) -> pyzipper.AESZipFile:
    archive = pyzipper.AESZipFile(source, "r")
    if password:
        archive.setpassword(password)
    return archive


def _zip_secret(source: Path) -> bytes | None:
    return DECRYPTION_SECRETS.peek(source.name,source_signature=_source_signature(source))


def preflight_source(source: Path, *, assume_settled: bool = False) -> dict[str, Any]:
    """Inspect one source without hashing, extracting, staging, or writing DB state."""
    if not source.is_file() or source.is_symlink():
        raise ValueError("source must be a regular non-symlink file")

    stat_result = source.stat()
    age_seconds = max(0.0, time.time() - stat_result.st_mtime)
    settled = bool(assume_settled) or age_seconds >= SETTLE_SECONDS
    blockers: list[str] = []
    warnings: list[str] = []
    is_zip = zipfile.is_zipfile(source)
    with source.open("rb") as prefix_stream:
        prefix = prefix_stream.read(4)
    expected_zip = source.suffix.lower() == ".zip" or prefix.startswith(b"PK\x03\x04") or prefix.startswith(b"PK\x05\x06")
    if expected_zip and not is_zip:
        blockers.append("corrupt_zip_container")
    manifest = {
        "present": False,
        "location": None,
        "size_bytes": None,
        "parseable": None,
    }
    archive: dict[str, Any] | None = None
    modality_counts: dict[str, int] = {}
    extension_counts: dict[str, int] = {}

    decryption = {
        "required": False,
        "protocol": None,
        "encrypted_members": 0,
        "secret_loaded": False,
        "secret_persisted": False,
        "plaintext_staging_expected": False,
    }

    if is_zip:
        secret = _zip_secret(source)
        with _open_zip(source, secret) as zf:
            infos = zf.infolist()
            safety = _zip_safety(infos)
            blockers.extend(safety["blockers"])
            if not safety.get("inspection_complete",True):
                # No manifest/member reads after the entry ceiling is exceeded.
                return {"ok":True,"schema":"MSC-INGEST-PREFLIGHT-1.0","source":{"name":source.name,"size_bytes":int(stat_result.st_size),"settled":settled,"container":"zip"},
                        "accepted":False,"blockers":blockers,"warnings":[],"archive":{"member_count":len(infos),"inspection_complete":False,"remediation":safety["remediation"]},
                        "decryption":decryption,"storage":{},"limits":ingest_limits(),"side_effects":{"staging_written":False,"database_written":False}}
            files = [info for info in infos if not info.is_dir()]
            total_unpacked = sum(max(0, int(info.file_size)) for info in files)
            largest = max((int(info.file_size) for info in files), default=0)
            encrypted = 0
            symlinks = 0
            unsafe_paths = 0
            oversized_members = 0
            manifest_candidates = 0

            for info in files:
                if _is_zip_symlink(info):
                    symlinks += 1
                    continue
                try:
                    rel = _safe_relative(info.filename)
                except ValueError:
                    unsafe_paths += 1
                    continue
                if info.flag_bits & 0x1:
                    encrypted += 1
                if int(info.file_size) > MAX_FILE_BYTES:
                    oversized_members += 1
                if rel.lower() in MANIFEST_NAMES:
                    manifest_candidates += 1
                    if not manifest["present"]:
                        manifest.update({
                            "present": True,
                            "location": rel,
                            "size_bytes": int(info.file_size),
                        })
                        if safety["blockers"]:
                            manifest["parseable"] = None
                        elif int(info.file_size) <= 2 * 1024 * 1024:
                            if (info.flag_bits & 0x1) and not secret:
                                manifest["parseable"] = None
                            else:
                                try:
                                    _parse_zip_generic_manifest(zf, info)
                                    manifest["parseable"] = True
                                except ManifestValidationError as exc:
                                    manifest["parseable"] = False
                                    manifest["error"] = {"field": exc.field, "code": exc.code}
                                except Exception:
                                    manifest["parseable"] = False
                                    manifest["error"] = {"field": "json", "code": "read_or_decryption_failed"}
                        else:
                            manifest["parseable"] = False
                            manifest["error"] = {"field": "json", "code": "size_limit"}
                    continue
                suffix = PurePosixPath(rel).suffix.lower() or "(none)"
                extension_counts[suffix] = extension_counts.get(suffix, 0) + 1
                modality = modality_for("", rel)
                modality_counts[modality] = modality_counts.get(modality, 0) + 1

            if encrypted:
                decryption.update({
                    "required": True,
                    "protocol": "zip-password",
                    "encrypted_members": encrypted,
                    "secret_loaded": bool(secret),
                    "plaintext_staging_expected": True,
                })
                if secret:
                    warnings.append(
                        f"{encrypted} encrypted archive member(s) will use the temporary in-memory decryption secret"
                    )
                else:
                    blockers.append(
                        f"{encrypted} encrypted archive member(s) require a temporary decryption passphrase"
                    )
            if manifest_candidates > 1:
                blockers.append("multiple ingest manifests are ambiguous")
                manifest["error"] = {"field": "root", "code": "multiple_manifests"}
            if manifest["present"] and manifest["parseable"] is False:
                error = manifest.get("error") or {}
                blockers.append(f"ingest manifest invalid: {error.get('field', 'json')}: {error.get('code', 'invalid')}")

            ratio = (float(total_unpacked) / float(stat_result.st_size)) if stat_result.st_size else None
            archive = {
                "member_count": len(infos),
                "file_member_count": len(files),
                "total_unpacked_bytes": total_unpacked,
                "largest_member_bytes": largest,
                "encrypted_members": encrypted,
                "symlink_members": safety["symlink_members"],
                "unsafe_path_members": safety["unsafe_path_members"],
                "oversized_members": safety["oversized_members"],
                "special_members": safety["special_members"],
                "path_collisions": safety["path_collisions"],
                "invalid_size_members": safety["invalid_size_members"],
                "compression_ratio": round(ratio, 3) if ratio is not None else None,
                "decryption_protocol": decryption["protocol"],
                "decryption_secret_loaded": decryption["secret_loaded"],
            }
            storage = _storage_state(stat_result.st_size + 2 * total_unpacked)
            target_storage = storage_preflight([('staging', STAGE_DIR, total_unpacked),
                ('source_archive', SOURCE_ARCHIVE_DIR, stat_result.st_size + total_unpacked)],margin=PREFLIGHT_STORAGE_MARGIN)
    else:
        sidecars = [
            source.with_name(source.name + ".ingest.json"),
            source.with_suffix(source.suffix + ".ingest.json") if source.suffix else source.with_name(source.name + ".ingest.json"),
        ]
        seen: set[Path] = set()
        for candidate in sidecars:
            if candidate in seen:
                continue
            seen.add(candidate)
            if candidate.is_file():
                manifest.update({
                    "present": True,
                    "location": candidate.name,
                    "size_bytes": int(candidate.stat().st_size),
                })
                try:
                    _parse_sidecar(candidate)
                    manifest["parseable"] = True
                except ManifestValidationError as exc:
                    manifest["parseable"] = False
                    manifest["error"] = {"field": exc.field, "code": exc.code}
                except OSError:
                    manifest["parseable"] = False
                    manifest["error"] = {"field": "json", "code": "read_failed"}
                break
        if stat_result.st_size > MAX_FILE_BYTES:
            blockers.append(f"source size {stat_result.st_size} exceeds direct-file limit {MAX_FILE_BYTES}")
        if manifest["present"] and manifest["parseable"] is False:
            error = manifest.get("error") or {}
            blockers.append(f"sidecar ingest manifest invalid: {error.get('field', 'json')}: {error.get('code', 'invalid')}")
        suffix = source.suffix.lower() or "(none)"
        extension_counts[suffix] = 1
        modality_counts[modality_for("", source.name)] = 1
        # Regular files are materialized into staging and then source-archived.
        storage = _storage_state(stat_result.st_size * 3)
        target_storage = storage_preflight([('staging', STAGE_DIR, stat_result.st_size),
            ('source_archive', SOURCE_ARCHIVE_DIR, stat_result.st_size * 2)],margin=PREFLIGHT_STORAGE_MARGIN)

    if not settled:
        warnings.append(
            f"source is still within the settle window ({age_seconds:.1f}s < {SETTLE_SECONDS:.1f}s)"
        )
    # The compatibility data-root counters are informational; actual
    # materialization budgets are grouped by target device.
    storage["sufficient"] = target_storage["sufficient"]
    storage["target_filesystems"] = target_storage
    for issue in target_storage["blockers"]:
        blockers.append(issue["code"])

    return {
        "ok": True,
        "schema": "MSC-INGEST-PREFLIGHT-1.0",
        "source": {
            "name": source.name,
            "size_bytes": int(stat_result.st_size),
            "modified_at_epoch": float(stat_result.st_mtime),
            "age_seconds": round(age_seconds, 3),
            "settled": settled,
            "container": "zip" if is_zip else "single-file",
        },
        "accepted": not blockers,
        "blockers": blockers,
        "warnings": warnings,
        "limits": ingest_limits(),
        "storage": storage,
        "manifest": manifest,
        "archive": archive,
        "decryption": decryption,
        "extension_counts": dict(sorted(extension_counts.items())),
        "modality_counts": dict(sorted(modality_counts.items())),
        "side_effects": {
            "source_hashed": False,
            "archive_extracted": False,
            "staging_written": False,
            "database_written": False,
            "authoritative_write_performed": False,
        },
    }


def preflight_drop(source_name: str | None = None) -> dict[str, Any]:
    if source_name is not None:
        name = str(source_name).strip()
        if not name or Path(name).name != name:
            raise ValueError("source must be a top-level drop filename")
        source = DROP_DIR / name
        if not source.exists():
            raise FileNotFoundError(name)
        items = [preflight_source(source)]
    else:
        items = []
        for source in sorted(DROP_DIR.iterdir(),key=lambda p:p.name.lower()):
            if not _eligible_drop_source(source):
                continue
            try:
                items.append(preflight_source(source))
            except Exception as exc:
                # One malformed archive must not abort unrelated inspections.
                items.append({"ok":False,"schema":"MSC-INGEST-PREFLIGHT-1.0",
                    "source":{"name":source.name},"accepted":False,
                    "blockers":["source_preflight_failed"],"warnings":[],
                    "error_code":type(exc).__name__,"side_effects":{"staging_written":False,"database_written":False}})
    return {
        "ok": True,
        "schema": "MSC-INGEST-DROP-PREFLIGHT-1.0",
        "accepted": all(item["accepted"] for item in items),
        "summary": {
            "sources": len(items),
            "accepted": sum(1 for item in items if item["accepted"]),
            "blocked": sum(1 for item in items if not item["accepted"]),
            "warnings": sum(len(item["warnings"]) for item in items),
        },
        "limits": ingest_limits(),
        "sources": items,
        "side_effects": {
            "scan_started": False,
            "staging_written": False,
            "database_written": False,
        },
    }


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def _source_signature(path: Path) -> tuple[int, int, int]:
    stat_result = path.stat()
    return (
        int(stat_result.st_size),
        int(stat_result.st_mtime_ns),
        int(getattr(stat_result, "st_ino", 0)),
    )


def _assert_source_unchanged(path: Path, signature: tuple[int, int, int], phase: str) -> None:
    current = _source_signature(path)
    if current != signature:
        raise ValueError(
            f"source changed during {phase}; wait for the copy/write to finish and preflight again"
        )


def _copy_source_archive_verified(source: Path, target: Path, expected_sha256: str) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    digest = hashlib.sha256()
    try:
        with source.open("rb") as src, target.open("wb") as dst:
            for chunk in iter(lambda: src.read(1024 * 1024), b""):
                digest.update(chunk)
                dst.write(chunk)
        shutil.copystat(source, target)
        if digest.hexdigest() != expected_sha256:
            raise ValueError("source changed while the encrypted/original source archive copy was being preserved")
    except Exception:
        target.unlink(missing_ok=True)
        raise


def _preserve_immutable_artifact_source(
    source: Path,
    *,
    job_id: str,
    relative_path: str,
    expected_sha256: str,
    expected_size: int,
) -> tuple[dict[str, Any], bool]:
    """Preserve exact artifact bytes outside mutable staging.

    The archive is content-addressed inside the ingest job, never overwritten,
    and verified both when first written and whenever reused.
    """
    digest = str(expected_sha256 or "").strip().lower()
    if len(digest) != 64 or any(ch not in "0123456789abcdef" for ch in digest):
        raise ValueError("artifact source archive requires a full sha256")
    if int(expected_size) < 0:
        raise ValueError("artifact source archive requires a non-negative size")

    archive_root = SOURCE_ARCHIVE_DIR / job_id / "artifacts"
    target = archive_root / digest[:2] / digest
    target.parent.mkdir(parents=True, exist_ok=True)

    def descriptor() -> dict[str, Any]:
        return {
            "schema": "MSC-IMMUTABLE-SOURCE-ARCHIVE-1.0",
            "archive_path": str(target),
            "relative_path": str(relative_path),
            "sha256": digest,
            "size_bytes": int(expected_size),
            "immutable": True,
            "write_once": True,
            "content_addressed": True,
            "derived_engines_may_rewrite": False,
        }

    def verify_existing() -> None:
        if target.is_symlink() or not target.is_file():
            raise ValueError("immutable artifact source archive target is not a regular file")
        if int(target.stat().st_size) != int(expected_size):
            raise ValueError("immutable artifact source archive size mismatch")
        if sha256_file(target) != digest:
            raise ValueError("immutable artifact source archive hash mismatch")
        # Reassert the intended filesystem guard without changing content.
        target.chmod(
            stat.S_IRUSR
            | stat.S_IRGRP
            | stat.S_IROTH
        )

    if target.exists() or target.is_symlink():
        verify_existing()
        return descriptor(), True

    temp = target.with_name(
        "." + target.name + "." + uuid.uuid4().hex + ".tmp"
    )
    copied_hash = hashlib.sha256()
    copied_size = 0
    try:
        with source.open("rb") as src, temp.open("xb") as dst:
            for chunk in iter(lambda: src.read(1024 * 1024), b""):
                copied_hash.update(chunk)
                copied_size += len(chunk)
                dst.write(chunk)
            dst.flush()
            os.fsync(dst.fileno())
        if copied_size != int(expected_size):
            raise ValueError("artifact source changed while immutable archive copy was written")
        if copied_hash.hexdigest() != digest:
            raise ValueError("artifact source hash changed while immutable archive copy was written")
        temp.chmod(
            stat.S_IRUSR
            | stat.S_IRGRP
            | stat.S_IROTH
        )
        try:
            # Same-directory hard-link creation is atomic and refuses to
            # overwrite an existing content-addressed archive object.
            os.link(temp, target)
        except FileExistsError:
            verify_existing()
            return descriptor(), True
        verify_existing()
        return descriptor(), False
    finally:
        temp.unlink(missing_ok=True)


def _evidence_governor_metadata(decision: dict[str, Any]) -> dict[str, Any]:
    return {
        "schema": str(decision.get("schema") or ""),
        "evidence_anchor_id": str(decision.get("anchor_id") or ""),
        "anchor_basis": str(decision.get("anchor_basis") or ""),
        "canonical_artifact_id": str(
            decision.get("canonical_artifact_id") or ""
        ),
        "canonical_content_sha256": str(
            decision.get("canonical_content_sha256") or ""
        ),
        "duplicate_of_artifact_id": (
            str(decision.get("duplicate_of_artifact_id") or "") or None
        ),
        "credit_status": str(decision.get("credit_status") or ""),
        "incremental_evidence_credit": float(
            decision.get("incremental_evidence_credit") or 0.0
        ),
        "is_canonical_anchor": bool(decision.get("is_canonical_anchor")),
        "duplicate_credit_decided": bool(
            decision.get("duplicate_credit_decided")
        ),
        "decision_basis": str(decision.get("decision_basis") or ""),
        "manifest_declared_credit": (
            str(decision.get("manifest_declared_credit") or "") or None
        ),
        "derived_engines_may_override": False,
    }


def _safe_relative(name: str) -> str:
    return safe_relative(name)


def _zip_safety(infos):
    return inspect_zip_members(infos, max_members=MAX_ARCHIVE_MEMBERS,
        max_file_bytes=MAX_FILE_BYTES, max_unpacked_bytes=MAX_UNPACKED_BYTES)


def _require_safe_zip(infos):
    safety = _zip_safety(infos)
    if safety["blockers"]:
        raise ValueError("archive safety preflight blocked: " + "; ".join(safety["blockers"]))


def _is_zip_symlink(info: zipfile.ZipInfo) -> bool:
    mode = (info.external_attr >> 16) & 0o170000
    return mode == stat.S_IFLNK


def _manifest_hints(manifest: Optional[dict[str, Any]], relative_path: str) -> dict[str, Any]:
    if not manifest:
        return {}

    hints: dict[str, Any] = {}
    defaults = manifest.get("defaults")
    if isinstance(defaults, dict):
        hints.update(defaults)

    if manifest.get("person_ref") and "person_ref" not in hints:
        hints["person_ref"] = manifest["person_ref"]
    require_review = manifest.get("require_review") is True or hints.get("require_review") is True

    for item in manifest.get("artifacts") or []:
        if not isinstance(item, dict):
            continue
        item_path = item.get("path")
        if isinstance(item_path, str) and item_path.replace("\\", "/").strip("/") == relative_path:
            hints.update(item)
            require_review = require_review or item.get("require_review") is True
            break
    if require_review:
        hints["require_review"] = True
    return hints


def _source_identity_descriptor(
    *,
    job_id: str,
    relative_path: str,
    sha256: str,
    size_bytes: int,
    hints: dict[str, Any],
) -> dict[str, Any]:
    """Return immutable byte identity plus deterministic source occurrence identity.

    Content identity is deliberately path-independent. Occurrence identity keeps
    container + logical path separate so the next Evidence Governor layer can
    decide duplicate/evidence credit without identity silently making that choice.
    """
    digest = str(sha256 or "").strip().lower()
    if len(digest) != 64 or any(ch not in "0123456789abcdef" for ch in digest):
        raise ValueError("source identity requires a full sha256")
    if int(size_bytes) < 0:
        raise ValueError("source identity requires a non-negative size")
    logical_path = _safe_relative(relative_path)

    job = STORE.get_job(job_id, include_artifacts=False)
    if not isinstance(job, dict):
        raise ValueError("source identity requires a persisted ingest job")
    container_sha256 = str(job.get("source_sha256") or "").strip().lower()
    if (
        len(container_sha256) != 64
        or any(ch not in "0123456789abcdef" for ch in container_sha256)
    ):
        raise ValueError("source identity requires the immutable container sha256")

    occurrence_seed = json.dumps(
        {
            "container_sha256": container_sha256,
            "logical_path": logical_path,
            "content_sha256": digest,
        },
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
    ).encode("utf-8")
    occurrence_sha256 = hashlib.sha256(occurrence_seed).hexdigest()

    trusted_manifest = bool(hints.get("trusted_package_manifest"))
    declared_sha256 = str(hints.get("expected_sha256") or "").strip().lower()
    manifest_hash_verified = bool(
        trusted_manifest
        and declared_sha256
        and declared_sha256 == digest
    )

    return {
        "schema": "MSC-SOURCE-IDENTITY-1.0",
        "identity_authority": "evidence_engine",
        "hash_algorithm": "sha256",
        "content_sha256": digest,
        "content_identity": "sha256:" + digest,
        "content_identity_path_independent": True,
        "size_bytes": int(size_bytes),
        "occurrence_sha256": occurrence_sha256,
        "occurrence_identity": "source-occurrence:sha256:" + occurrence_sha256,
        "container_sha256": container_sha256,
        "container_identity": "sha256:" + container_sha256,
        "logical_path": logical_path,
        "trusted_manifest": trusted_manifest,
        "manifest_declared_sha256": declared_sha256 or None,
        "manifest_hash_verified": manifest_hash_verified,
        "evidence_anchor_decision": "pending_evidence_governor",
        "duplicate_credit_decided": False,
        "derived_engines_may_rewrite": False,
    }


def _parse_sidecar(candidate: Path):
    if candidate.is_symlink():
        raise ManifestValidationError("json", "symlink_sidecar")
    with candidate.open("rb") as stream:
        return parse_manifest_bytes(stream.read(MAX_MANIFEST_BYTES + 1))


def _parse_zip_generic_manifest(zf, info):
    if info.file_size > MAX_MANIFEST_BYTES:
        raise ManifestValidationError("json", "size_limit")
    with zf.open(info, "r") as stream:
        return parse_manifest_bytes(stream.read(MAX_MANIFEST_BYTES + 1))


def _read_sidecar_manifest(source: Path) -> Optional[dict[str, Any]]:
    candidates = [
        source.with_name(source.name + ".ingest.json"),
        source.with_suffix(source.suffix + ".ingest.json") if source.suffix else source.with_name(source.name + ".ingest.json"),
    ]
    seen: set[Path] = set()
    for candidate in candidates:
        if candidate in seen:
            continue
        seen.add(candidate)
        if candidate.is_file():
            return _parse_sidecar(candidate)
    return None


def _read_zip_manifest(source: Path) -> Optional[dict[str, Any]]:
    secret = _zip_secret(source)
    with _open_zip(source, secret) as zf:
        infos = zf.infolist()
        _require_safe_zip(infos)
        candidates = [info for info in infos if not info.is_dir()
                      and _safe_relative(info.filename).lower() in MANIFEST_NAMES]
        if len(candidates) > 1:
            raise ManifestValidationError("root", "multiple_manifests")
        for info in candidates:
            rel = _safe_relative(info.filename)
            if rel.lower() in MANIFEST_NAMES:
                if info.file_size > 2 * 1024 * 1024:
                    raise ValueError("ingest manifest is too large")
                if (info.flag_bits & 0x1) and not secret:
                    raise ValueError("encrypted ingest manifest requires a temporary decryption passphrase")
                try:
                    return _parse_zip_generic_manifest(zf, info)
                except (RuntimeError, pyzipper.BadZipFile) as exc:
                    raise ValueError("encrypted ingest manifest could not be decrypted with the supplied passphrase") from exc

        # Curated project export packages may carry richer provenance manifests
        # than the generic _msc_ingest.json schema. Translate known package
        # formats into the same internal manifest contract.
        try:
            packaged = parse_learning_thor_package(zf)
        except (RuntimeError, pyzipper.BadZipFile) as exc:
            raise ValueError("packaged ingest manifest could not be read") from exc
        if packaged:
            return packaged
    return None


def _source_manifest(source: Path) -> Optional[dict[str, Any]]:
    if zipfile.is_zipfile(source):
        return _read_zip_manifest(source)
    return _read_sidecar_manifest(source)


def _manifest_source_project(manifest: Optional[dict[str, Any]]) -> Optional[str]:
    if not manifest:
        return None
    value = manifest.get("source_project")
    if value is None:
        return None
    return str(value)[:200]


def _stream_to_work(
    stream: BinaryIO,
    work_target: Path,
    *,
    size_limit: int = MAX_FILE_BYTES,
    lease_check=None,
) -> tuple[str, int, str]:
    work_target.parent.mkdir(parents=True, exist_ok=True)
    h = hashlib.sha256()
    size = 0
    sample = bytearray()
    with work_target.open("xb") as out:
        while True:
            if lease_check is not None and not lease_check():
                raise ValueError("decryption_secret_expired")
            chunk = stream.read(1024 * 1024)
            if not chunk:
                break
            size += len(chunk)
            if size > size_limit:
                raise ValueError(f"artifact exceeds size limit: {size} > {size_limit}")
            h.update(chunk)
            if len(sample) < 32768:
                sample.extend(chunk[: 32768 - len(sample)])
            out.write(chunk)
        out.flush()
        os.fsync(out.fileno())
    mark_work_verified(STORE,work_target,h.hexdigest(),size)
    decoded_sample, _ = decode_text(bytes(sample), complete=size <= len(sample))
    sample_text = decoded_sample or ""
    return h.hexdigest(), size, sample_text


def _stage_target(job_root: Path, route: str, relative_path: str) -> Path:
    safe_route = _safe_relative(route)
    safe_rel = _safe_relative(relative_path)
    target = job_root / "routes" / safe_route / safe_rel
    resolved_root = (job_root / "routes").resolve()
    resolved_target = target.resolve()
    if resolved_root != resolved_target and resolved_root not in resolved_target.parents:
        raise ValueError("staging path escaped job root")
    return target


def _record_staged_artifact(
    *,
    job_id: str,
    job_root: Path,
    relative_path: str,
    work_path: Path,
    sha256: str,
    size_bytes: int,
    sample_text: str,
    manifest: Optional[dict[str, Any]],
    metadata: Optional[dict[str, Any]] = None,
) -> dict[str, Any]:
    hints = _manifest_hints(manifest, relative_path)
    verify_manifest_artifact(hints, sha256=sha256, size_bytes=size_bytes)
    classification = classify_artifact(relative_path, hints=hints, sample_text=sample_text)
    with work_path.open("rb") as source_prefix:
        classification, format_evidence = apply_format_guard(
            classification, relative_path, source_prefix.read(PREFIX_BYTES))
    source_tier_assignment = assign_source_tier(
        declared_source_tier=hints.get("source_tier"),
        artifact_class=hints.get("artifact_class"),
        raw_source=bool(hints.get("raw_source")),
        trusted_manifest=bool(hints.get("trusted_package_manifest")),
        source_kind=hints.get("source_kind"),
        content_origin=hints.get("content_origin"),
    )
    contextual_telemetry_governance = govern_contextual_telemetry(
        telemetry_kind=(
            hints.get("contextual_telemetry_kind")
            or hints.get("telemetry_kind")
        ),
        source_kind=hints.get("source_kind"),
        content_origin=hints.get("content_origin"),
        source_tier_assignment=source_tier_assignment,
    )
    source_identity = _source_identity_descriptor(
        job_id=job_id,
        relative_path=relative_path,
        sha256=sha256,
        size_bytes=size_bytes,
        hints=hints,
    )
    archive_descriptor, archive_reused = _preserve_immutable_artifact_source(
        work_path,
        job_id=job_id,
        relative_path=relative_path,
        expected_sha256=sha256,
        expected_size=size_bytes,
    )

    # Resume an interrupted job without duplicating already verified artifacts.
    existing = STORE.artifact_by_identity(job_id, relative_path, sha256)
    if existing:
        governor_decision = STORE.assign_evidence_anchor(
            existing["id"],
            content_sha256=sha256,
            occurrence_identity=source_identity["occurrence_identity"],
            trusted_manifest=bool(hints.get("trusted_package_manifest")),
            project_relative_path=str(
                hints.get("project_relative_path") or relative_path
            ),
            duplicate_group_size=int(
                hints.get("duplicate_group_size") or 1
            ),
            duplicate_paths=hints.get("duplicate_paths") or "",
            manifest_declared_credit=(
                str(hints.get("evidence_credit") or "") or None
            ),
        )
        governor_metadata = _evidence_governor_metadata(
            governor_decision
        )
        source_identity = {
            **source_identity,
            "evidence_anchor_id": governor_metadata["evidence_anchor_id"],
            "duplicate_credit_decided": True,
            "credit_status": governor_metadata["credit_status"],
            "incremental_evidence_credit": governor_metadata[
                "incremental_evidence_credit"
            ],
        }
        existing_metadata = (
            dict(existing.get("metadata") or {})
            if isinstance(existing.get("metadata"), dict)
            else {}
        )
        metadata_changed = False
        if existing_metadata.get("raw_source_archive") != archive_descriptor:
            existing_metadata["raw_source_archive"] = archive_descriptor
            metadata_changed = True
        if existing_metadata.get("source_identity") != source_identity:
            existing_metadata["source_identity"] = source_identity
            metadata_changed = True
        if existing_metadata.get("evidence_governor") != governor_metadata:
            existing_metadata["evidence_governor"] = governor_metadata
            metadata_changed = True
        if existing_metadata.get("source_tier_assignment") != source_tier_assignment:
            existing_metadata["source_tier_assignment"] = source_tier_assignment
            metadata_changed = True
        if contextual_telemetry_governance.get("status") == "governed":
            if (
                existing_metadata.get("contextual_telemetry_governance")
                != contextual_telemetry_governance
            ):
                existing_metadata["contextual_telemetry_governance"] = (
                    contextual_telemetry_governance
                )
                metadata_changed = True
        if metadata_changed:
            existing = STORE.replace_artifact_metadata(
                existing["id"],
                existing_metadata,
                note=(
                    "immutable source archive/source identity linked "
                    "during ingest resume"
                ),
                queue_projection=False,
            )
        staged_value = existing.get("staged_path")
        staged = Path(staged_value) if staged_value else None
        if staged and staged.is_file() and sha256_file(staged) == sha256:
            discard_work(STORE,work_path)
            STORE.event(
                job_id=job_id,
                artifact_id=existing["id"],
                event_type="ARTIFACT_RESUME_VERIFIED",
                detail={"relative_path": relative_path, "sha256": sha256},
            )
            return existing
        if existing.get("status") in {"REJECTED","SUPERSEDED"}:
            discard_work(STORE,work_path)
            return existing
        target = _stage_target(job_root, classification.proposed_route, relative_path)
        target.parent.mkdir(parents=True, exist_ok=True)
        target = target.with_name(target.name+".restaged-"+uuid.uuid4().hex)
        publish_work(STORE,work_path,target,digest=sha256,size=size_bytes,root=job_root,verify=inspect_source)
        return STORE.restage_artifact(existing["id"], str(target), note="verified source bytes restaged after interrupted job")

    target = _stage_target(job_root, classification.proposed_route, relative_path)
    target.parent.mkdir(parents=True, exist_ok=True)

    if target.exists() or target.is_symlink():
        target = target.with_name(f"{target.stem}__{sha256[:10]}_{uuid.uuid4().hex}{target.suffix}")
    publish_work(STORE,work_path,target,digest=sha256,size=size_bytes,root=job_root,verify=inspect_source)

    multimodal = analyze_artifact(
        relative_path,
        media_type=classification.media_type,
        size_bytes=size_bytes,
        sample_text=sample_text,
    )
    artifact_metadata = dict(metadata or {})
    artifact_metadata["classification_receipt"] = classification.receipt()
    artifact_metadata["source_format_evidence"] = format_evidence
    artifact_metadata["route_trace"] = route_trace(classification,
        observed=classification.observed_domain_codes,
        explicit_hint=classification.explicit_route_hint_present,
        format_condition=format_evidence["condition"])
    artifact_metadata["raw_source_archive"] = archive_descriptor
    artifact_metadata["source_identity"] = source_identity
    artifact_metadata["source_tier_assignment"] = source_tier_assignment
    if contextual_telemetry_governance.get("status") == "governed":
        artifact_metadata["contextual_telemetry_governance"] = (
            contextual_telemetry_governance
        )
    artifact_metadata["multimodal"] = multimodal
    binary_receipt = binary_metadata(relative_path, classification.media_type, size_bytes,
                                     format_evidence, multimodal["modality"])
    if binary_receipt is not None:
        artifact_metadata["binary_metadata"] = binary_receipt
    try:
        artifact_metadata["content_analysis"] = analyze_content(
            target,
            relative_path=relative_path,
            media_type=classification.media_type,
        )
    except Exception as exc:
        artifact_metadata["content_analysis"] = {
            "schema": "MSC-INGEST-CONTENT-ANALYSIS-1.0",
            "status": "analysis_failed",
            "error": type(exc).__name__,
            "raw_text_copied_to_metadata": False,
            "semantic_status": "candidate_only",
            "owner_review_required_for_learning": True,
        }
    classification = apply_analysis_guard(classification, artifact_metadata["content_analysis"])
    if artifact_metadata.get("nested_archive_status") == "nested_archive_depth_exceeded":
        from dataclasses import replace
        classification = replace(classification, disposition="QUARANTINE", reason=classification.reason+"; nested archive depth exceeded")
    artifact_metadata["classification_receipt"] = classification.receipt()
    artifact_metadata["route_trace"] = route_trace(classification,
        observed=classification.observed_domain_codes,
        explicit_hint=classification.explicit_route_hint_present,
        format_condition=format_evidence["condition"])
    artifact_metadata["extraction_coverage"] = extraction_coverage(
        relative_path, classification.media_type, artifact_metadata["content_analysis"])
    if hints:
        package_keys = (
            "trusted_package_manifest", "package_version", "project_relative_path",
            "event_date_from_path", "era", "artifact_class", "source_tier", "ellie_side_evidence",
            "thor_growth_evidence", "raw_source", "related_person_refs",
            "evidence_credit", "duplicate_group_size", "duplicate_paths", "notes",
            "canonical_reference_paths", "canonical_decode_available",
            "canonical_interaction_decode",
            "canonical_interaction_decode_available", "project_scoped",
            "contextual_telemetry_kind", "telemetry_kind",
            "source_kind", "content_origin",
            "conversation_recovery",
        )
        package_metadata = {key: hints.get(key) for key in package_keys if key in hints}
        if package_metadata:
            artifact_metadata["package"] = package_metadata
            artifact_metadata["related_person_refs"] = list(hints.get("related_person_refs") or [])

    artifact_id = "art_" + uuid.uuid4().hex
    artifact = {
        "id": artifact_id,
        "job_id": job_id,
        "relative_path": relative_path,
        "sha256": sha256,
        "size_bytes": size_bytes,
        "media_type": classification.media_type,
        "artifact_type": classification.artifact_type,
        "domain": classification.domain,
        "person_ref": classification.person_ref,
        "confidence": classification.confidence,
        "proposed_route": classification.proposed_route,
        "disposition": classification.disposition,
        "status": "STAGED",
        "staged_path": str(target),
        "reason": classification.reason,
        "metadata": artifact_metadata,
    }
    inspect_source(target,sha256,expected_size=size_bytes,root=job_root)
    STORE.add_artifact(artifact)
    governor_decision = STORE.assign_evidence_anchor(
        artifact_id,
        content_sha256=sha256,
        occurrence_identity=source_identity["occurrence_identity"],
        trusted_manifest=bool(hints.get("trusted_package_manifest")),
        project_relative_path=str(
            hints.get("project_relative_path") or relative_path
        ),
        duplicate_group_size=int(hints.get("duplicate_group_size") or 1),
        duplicate_paths=hints.get("duplicate_paths") or "",
        manifest_declared_credit=(
            str(hints.get("evidence_credit") or "") or None
        ),
    )
    governor_metadata = _evidence_governor_metadata(governor_decision)
    source_identity = {
        **source_identity,
        "evidence_anchor_id": governor_metadata["evidence_anchor_id"],
        "duplicate_credit_decided": True,
        "credit_status": governor_metadata["credit_status"],
        "incremental_evidence_credit": governor_metadata[
            "incremental_evidence_credit"
        ],
    }
    artifact_metadata["source_identity"] = source_identity
    artifact_metadata["evidence_governor"] = governor_metadata
    artifact = STORE.replace_artifact_metadata(
        artifact_id,
        artifact_metadata,
        note="Evidence Governor duplicate decision",
        queue_projection=False,
    )
    superseded = []
    if hints.get("trusted_package_manifest"):
        superseded = STORE.supersede_unresolved_by_sha(
            sha256,
            winner_artifact_id=artifact_id,
            winner_job_id=job_id,
        )
        if superseded:
            artifact_metadata["superseded_prior_artifact_ids"] = list(superseded)
            artifact = STORE.replace_artifact_metadata(
                artifact_id,
                artifact_metadata,
                note="trusted package supersession lineage",
                # This artifact is still being assembled inside process_source.
                # The completed job publishes one projection generation after
                # all artifacts, lineage, archive verification, and auto-routing
                # are durable. Publishing here can expose a partial job.
                queue_projection=False,
            )
    STORE.event(
        job_id=job_id,
        artifact_id=artifact_id,
        event_type="ARTIFACT_STAGED",
        detail={
            "relative_path": relative_path,
            "domain": classification.domain,
            "person_ref": classification.person_ref,
            "proposed_route": classification.proposed_route,
            "disposition": classification.disposition,
            "modality": multimodal["modality"],
            "extraction_status": multimodal["extraction"]["status"],
            "content_analysis_status": artifact_metadata["content_analysis"].get("status"),
            "system_definition_candidate": bool(
                artifact_metadata["content_analysis"].get("system_definition_candidate")
            ),
            "trusted_package_manifest": bool(hints.get("trusted_package_manifest")),
            "artifact_class": hints.get("artifact_class"),
            "related_person_refs": list(hints.get("related_person_refs") or []),
            "canonical_decode_available": bool(hints.get("canonical_decode_available")),
            "superseded_prior_artifacts": superseded,
            "raw_source_archive": {
                "schema": archive_descriptor["schema"],
                "archive_path": archive_descriptor["archive_path"],
                "sha256": archive_descriptor["sha256"],
                "size_bytes": archive_descriptor["size_bytes"],
                "immutable": True,
                "reused": archive_reused,
            },
            "source_identity": {
                "schema": source_identity["schema"],
                "content_identity": source_identity["content_identity"],
                "occurrence_identity": source_identity["occurrence_identity"],
                "container_identity": source_identity["container_identity"],
                "logical_path": source_identity["logical_path"],
                "duplicate_credit_decided": True,
                "evidence_anchor_id": source_identity["evidence_anchor_id"],
                "credit_status": source_identity["credit_status"],
                "incremental_evidence_credit": source_identity[
                    "incremental_evidence_credit"
                ],
            },
            "source_tier_assignment": source_tier_assignment,
            "contextual_telemetry_governance": (
                contextual_telemetry_governance
                if contextual_telemetry_governance.get("status") == "governed"
                else None
            ),
            "evidence_governor": governor_metadata,
        },
    )
    return artifact


def _screenshot_archive_descriptor(
    artifact: dict[str, Any],
) -> dict[str, Any] | None:
    metadata = (
        artifact.get("metadata")
        if isinstance(artifact.get("metadata"), dict)
        else {}
    )
    package = (
        metadata.get("package")
        if isinstance(metadata.get("package"), dict)
        else {}
    )
    artifact_class = str(
        package.get("artifact_class") or ""
    ).strip().upper()
    if artifact_class not in SCREENSHOT_ARTIFACT_CLASSES:
        return None

    source_identity = (
        metadata.get("source_identity")
        if isinstance(metadata.get("source_identity"), dict)
        else {}
    )
    archive = (
        metadata.get("raw_source_archive")
        if isinstance(metadata.get("raw_source_archive"), dict)
        else {}
    )
    if (
        source_identity.get("schema") != "MSC-SOURCE-IDENTITY-1.0"
        or archive.get("schema") != "MSC-IMMUTABLE-SOURCE-ARCHIVE-1.0"
    ):
        return None

    governor = (
        metadata.get("evidence_governor")
        if isinstance(metadata.get("evidence_governor"), dict)
        else {}
    )
    canonical_sections = (
        package.get("canonical_interaction_decode")
        if isinstance(package.get("canonical_interaction_decode"), list)
        else []
    )
    group_ids = sorted({
        str(section.get("group_id") or "").strip()
        for section in canonical_sections
        if isinstance(section, dict)
        and str(section.get("group_id") or "").strip()
    })
    reference_paths = sorted({
        str(value).strip()
        for value in (
            package.get("canonical_reference_paths")
            if isinstance(package.get("canonical_reference_paths"), list)
            else []
        )
        if str(value).strip()
    })
    return {
        "schema": SCREENSHOT_ARCHIVE_LINK_SCHEMA,
        "status": (
            "linked"
            if reference_paths or group_ids
            else "archived_unreferenced"
        ),
        "artifact_id": str(artifact.get("id") or ""),
        "job_id": str(artifact.get("job_id") or ""),
        "relative_path": str(artifact.get("relative_path") or ""),
        "project_relative_path": str(
            package.get("project_relative_path")
            or artifact.get("relative_path")
            or ""
        ),
        "artifact_class": artifact_class,
        "source_identity": {
            "schema": source_identity.get("schema"),
            "identity_authority": source_identity.get("identity_authority"),
            "content_identity": source_identity.get("content_identity"),
            "content_sha256": source_identity.get("content_sha256"),
            "occurrence_identity": source_identity.get("occurrence_identity"),
            "container_identity": source_identity.get("container_identity"),
            "evidence_anchor_id": source_identity.get("evidence_anchor_id"),
            "derived_engines_may_rewrite": source_identity.get(
                "derived_engines_may_rewrite"
            ),
        },
        "immutable_archive": {
            "schema": archive.get("schema"),
            "archive_path": archive.get("archive_path"),
            "sha256": archive.get("sha256"),
            "size_bytes": archive.get("size_bytes"),
            "immutable": archive.get("immutable"),
            "write_once": archive.get("write_once"),
            "content_addressed": archive.get("content_addressed"),
            "derived_engines_may_rewrite": archive.get(
                "derived_engines_may_rewrite"
            ),
        },
        "evidence_anchor": {
            "evidence_anchor_id": governor.get("evidence_anchor_id"),
            "credit_status": governor.get("credit_status"),
            "incremental_evidence_credit": governor.get(
                "incremental_evidence_credit"
            ),
        },
        "canonical_reference_paths": reference_paths,
        "canonical_group_ids": group_ids,
        "link_authority": "evidence_engine",
        "exact_source_identity_required": True,
        "filename_only_link_is_authoritative": False,
        "derived_engines_may_rewrite": False,
    }


def _resolve_screenshot_archive_refs(
    linked_names: list[Any],
    archive_links_by_filename: dict[str, list[dict[str, Any]]],
) -> list[dict[str, Any]]:
    resolved: list[dict[str, Any]] = []
    seen: set[str] = set()
    for raw_name in linked_names[:100]:
        requested = PurePosixPath(
            str(raw_name or "").replace("\\", "/")
        ).name.strip()
        if not requested:
            continue
        key = requested.casefold()
        if key in seen:
            continue
        seen.add(key)
        matches = archive_links_by_filename.get(key, [])
        if len(matches) == 1:
            resolved.append({
                **matches[0],
                "status": "linked",
                "requested_filename": requested,
                "link_basis": "unique_job_filename_match",
            })
            continue
        resolved.append({
            "schema": SCREENSHOT_ARCHIVE_LINK_SCHEMA,
            "status": (
                "unresolved_ambiguous_filename"
                if len(matches) > 1
                else "unresolved_missing_filename"
            ),
            "requested_filename": requested,
            "candidate_artifact_ids": [
                str(match.get("artifact_id") or "")
                for match in matches
                if str(match.get("artifact_id") or "")
            ],
            "link_authority": "evidence_engine",
            "source_identity_established": False,
            "filename_only_link_is_authoritative": False,
            "derived_engines_may_rewrite": False,
        })
    return resolved


def _link_learning_thor_screenshot_archives(
    job_id: str,
    artifacts: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    descriptors_by_artifact: dict[str, dict[str, Any]] = {}
    by_filename: dict[str, list[dict[str, Any]]] = {}

    for artifact in artifacts:
        descriptor = _screenshot_archive_descriptor(artifact)
        if not descriptor:
            continue
        artifact_id = str(artifact.get("id") or "")
        if not artifact_id:
            continue
        descriptors_by_artifact[artifact_id] = descriptor
        filename = PurePosixPath(
            str(artifact.get("relative_path") or "").replace("\\", "/")
        ).name.casefold()
        if filename:
            by_filename.setdefault(filename, []).append(descriptor)

    if not descriptors_by_artifact:
        return artifacts

    updated_artifacts: list[dict[str, Any]] = []
    for artifact in artifacts:
        metadata = (
            dict(artifact.get("metadata") or {})
            if isinstance(artifact.get("metadata"), dict)
            else {}
        )
        package = (
            dict(metadata.get("package") or {})
            if isinstance(metadata.get("package"), dict)
            else {}
        )
        changed = False
        artifact_id = str(artifact.get("id") or "")

        descriptor = descriptors_by_artifact.get(artifact_id)
        if descriptor and metadata.get("screenshot_archive_link") != descriptor:
            metadata["screenshot_archive_link"] = descriptor
            changed = True

        sections = (
            package.get("canonical_interaction_decode")
            if isinstance(package.get("canonical_interaction_decode"), list)
            else []
        )
        if sections:
            rewritten_sections: list[Any] = []
            section_changed = False
            for section in sections:
                if not isinstance(section, dict):
                    rewritten_sections.append(section)
                    continue
                rewritten = dict(section)
                linked_names = (
                    list(section.get("linked_screenshot_names") or [])
                    if isinstance(section.get("linked_screenshot_names"), list)
                    else []
                )
                archive_refs = _resolve_screenshot_archive_refs(
                    linked_names,
                    by_filename,
                )
                if rewritten.get("linked_screenshot_archive_refs") != archive_refs:
                    rewritten["linked_screenshot_archive_refs"] = archive_refs
                    section_changed = True
                rewritten_sections.append(rewritten)
            if section_changed:
                package["canonical_interaction_decode"] = rewritten_sections
                metadata["package"] = package
                changed = True

        if changed:
            updated = STORE.replace_artifact_metadata(
                artifact_id,
                metadata,
                note=(
                    "Learning Thor screenshot archive linkage resolved after "
                    "all package members were staged"
                ),
                queue_projection=False,
            )
            STORE.event(
                job_id=job_id,
                artifact_id=artifact_id,
                event_type="SCREENSHOT_ARCHIVE_LINKAGE_RESOLVED",
                detail={
                    "schema": SCREENSHOT_ARCHIVE_LINK_SCHEMA,
                    "linked": bool(descriptor),
                    "canonical_sections": len(sections),
                },
            )
            updated_artifacts.append(updated)
        else:
            updated_artifacts.append(artifact)
    return updated_artifacts


def _process_regular_file(
    source: Path,
    *,
    job_id: str,
    job_root: Path,
    manifest: Optional[dict[str, Any]],
    relative_path: Optional[str] = None,
) -> list[dict[str, Any]]:
    rel = _safe_relative(relative_path or source.name)
    work = new_work(STORE,job_id,job_root)
    try:
        with source.open("rb") as stream:
            digest, size, sample = _stream_to_work(stream, work)
    except Exception:
        discard_work(STORE,work)
        raise
    return [
        _record_staged_artifact(
            job_id=job_id,
            job_root=job_root,
            relative_path=rel,
            work_path=work,
            sha256=digest,
            size_bytes=size,
            sample_text=sample,
            manifest=manifest,
            metadata={"container": "single-file"},
        )
    ]


def _process_zip(
    source: Path,
    *,
    job_id: str,
    job_root: Path,
    manifest: Optional[dict[str, Any]],
) -> list[dict[str, Any]]:
    results: list[dict[str, Any]] = []
    secret = _zip_secret(source)
    lease_id = DECRYPTION_SECRETS.status(source.name)["secret_id"]
    lease_check = lambda: DECRYPTION_SECRETS.valid(source.name,lease_id,source_signature=_source_signature(source))
    encrypted_count = 0
    with _open_zip(source, secret) as zf:
        infos = zf.infolist()
        _require_safe_zip(infos)
        if not secret and any(info.flag_bits & 0x1 for info in infos if not info.is_dir()):
            raise ValueError("encrypted archive members require a temporary decryption passphrase")

        for info in infos:
            if info.is_dir():
                continue
            rel = _safe_relative(info.filename)
            if rel.lower() in MANIFEST_NAMES:
                continue
            package_manifest_member = (
                ((manifest or {}).get("package") or {}).get("manifest_member")
                if isinstance((manifest or {}).get("package"), dict)
                else None
            )
            if package_manifest_member and rel == package_manifest_member:
                continue
            encrypted_member = bool(info.flag_bits & 0x1)
            if encrypted_member:
                encrypted_count += 1
                if not secret or not lease_check():
                    raise ValueError("decryption_secret_expired_or_required")
            if info.file_size > MAX_FILE_BYTES:
                raise ValueError(f"archive member exceeds size limit: {rel}")

            work = new_work(STORE,job_id,job_root)
            try:
                with zf.open(info, "r") as stream:
                    digest, size, sample = _stream_to_work(
                        stream, work, size_limit=min(MAX_FILE_BYTES, int(info.file_size)),
                        lease_check=lease_check if encrypted_member else None)
                if encrypted_member and not lease_check():
                    raise ValueError("decryption_secret_expired")
                if size != int(info.file_size):
                    raise ValueError("archive member actual size differs from declared size")
            except (pyzipper.BadZipFile, zipfile.BadZipFile) as exc:
                discard_work(STORE,work)
                raise ValueError("corrupt_archive_member") from exc
            except RuntimeError as exc:
                discard_work(STORE,work)
                raise ValueError("archive_member_read_or_decryption_failed") from exc
            except Exception:
                discard_work(STORE,work)
                raise
            # Nested archives are opaque evidence, never recursively expanded.
            with work.open("rb") as nested_stream:
                nested_prefix=nested_stream.read(8)
            nested_archive = rel.lower().endswith((".zip",".tar",".tgz",".tar.gz",".7z",".rar")) or nested_prefix.startswith((b"PK\x03\x04",b"PK\x05\x06",b"7z\xbc\xaf\x27\x1c",b"Rar!"))
            if encrypted_member and not lease_check():
                discard_work(STORE,work)
                raise ValueError("decryption_secret_expired")
            results.append(
                _record_staged_artifact(
                    job_id=job_id,
                    job_root=job_root,
                    relative_path=rel,
                    work_path=work,
                    sha256=digest,
                    size_bytes=size,
                    sample_text=sample,
                    manifest=manifest,
                    metadata={
                        "container": "zip",
                        "compressed_size": int(info.compress_size),
                        "zip_crc": int(info.CRC),
                        "encrypted_container_member": encrypted_member,
                        "decryption_protocol": "zip-password" if encrypted_member else None,
                        "decryption_secret_persisted": False,
                        "nested_archive_depth_limit": 1 if nested_archive else None,
                        "nested_archive_status": "nested_archive_depth_exceeded" if nested_archive else None,
                    },
                )
            )
    return results


def _summarize_artifacts(artifacts: list[dict[str, Any]]) -> tuple[str, dict[str, Any]]:
    dispositions = [a["disposition"] for a in artifacts]
    if "QUARANTINE" in dispositions:
        job_disposition = "QUARANTINE"
    elif "REVIEW_REQUIRED" in dispositions:
        job_disposition = "REVIEW_REQUIRED"
    else:
        job_disposition = "AUTO_STAGE"

    domain_counts: dict[str, int] = {}
    person_counts: dict[str, int] = {}
    modality_counts: dict[str, int] = {}
    for artifact in artifacts:
        domain = artifact["domain"]
        domain_counts[domain] = domain_counts.get(domain, 0) + 1
        person = artifact.get("person_ref") or "unassigned"
        person_counts[person] = person_counts.get(person, 0) + 1
        modality = ((artifact.get("metadata") or {}).get("multimodal") or {}).get("modality") or "unknown"
        modality_counts[modality] = modality_counts.get(modality, 0) + 1

    summary = {
        "artifact_count": len(artifacts),
        "domain_counts": domain_counts,
        "person_counts": person_counts,
        "modality_counts": modality_counts,
        "auto_stage_count": dispositions.count("AUTO_STAGE"),
        "review_required_count": dispositions.count("REVIEW_REQUIRED"),
        "quarantine_count": dispositions.count("QUARANTINE"),
    }
    return job_disposition, summary


@serialized_intake
def process_source(
    source: Path,
    *,
    assume_settled: bool = False,
    relative_path: Optional[str] = None,
    source_project: Optional[str] = None,
) -> dict[str, Any]:
    stat_result = source.stat()
    explicit_project = str(source_project or "").strip()[:200] or None
    logical_path = str(relative_path or "").replace("\\", "/").strip("/")
    if "/" in logical_path:
        inferred_project = logical_path.split("/", 1)[0].strip()[:200] or None
    else:
        source_label = source.name
        for suffix in (".folder.zip", ".tar.gz", ".tar.bz2", ".tar.xz", ".zip"):
            if source_label.lower().endswith(suffix):
                source_label = source_label[:-len(suffix)]
                break
        else:
            source_label = Path(source_label).stem
        inferred_project = source_label.strip()[:200] or None
    requested_project = explicit_project
    if not source.is_file():
        raise ValueError("source must be a regular file")
    source_signature = _source_signature(source)
    preflight = preflight_source(source, assume_settled=assume_settled)
    _assert_source_unchanged(source, source_signature, "preflight")

    # Encrypted sources are deduplicated by source bytes even after their
    # temporary key has expired, so later auto/manual scans do not repeatedly
    # report "secret required" for material already staged successfully.
    decryption = preflight.get("decryption") or {}
    if not preflight["accepted"] and decryption.get("required") and not decryption.get("secret_loaded"):
        source_sha = sha256_file(source)
        existing = STORE.job_by_sha(source_sha)
        if existing and existing.get("status") not in {"FAILED", "PROCESSING"}:
            existing_project = str(existing.get("source_project") or "").strip()
            dedupe_project = requested_project or (
                inferred_project if not existing_project else None
            )
            if dedupe_project and dedupe_project != existing_project:
                existing = STORE.update_job_project(
                    existing["id"],
                    dedupe_project,
                    note=(
                        "owner supplied project on repeated encrypted source intake"
                        if requested_project
                        else "filled missing project from immutable source identity"
                    ),
                )
            return {"deduplicated": True, "job": existing}
        raise ValueError("preflight blocked: " + "; ".join(preflight["blockers"]))

    if not preflight["accepted"]:
        if decryption.get("secret_loaded"):
            DECRYPTION_SECRETS.clear(source.name)
        raise ValueError("preflight blocked: " + "; ".join(preflight["blockers"]))

    source_sha = sha256_file(source)
    _assert_source_unchanged(source, source_signature, "source hashing")
    existing = STORE.job_by_sha(source_sha)
    if existing and existing.get("status")=="FAILED" and not assume_settled:
        raise ValueError("failed_source_requires_explicit_recovery")
    if existing and existing.get("status") not in {"FAILED", "PROCESSING"}:
        existing_project = str(existing.get("source_project") or "").strip()
        dedupe_project = requested_project or (
            inferred_project if not existing_project else None
        )
        if dedupe_project and dedupe_project != existing_project:
            existing = STORE.update_job_project(
                existing["id"],
                dedupe_project,
                note=(
                    "owner supplied project on repeated source intake"
                    if requested_project
                    else "filled missing project from immutable source identity"
                ),
            )
    if existing and existing.get("status") not in {"FAILED", "PROCESSING"}:
        # Folder uploads may contain byte-identical files at different logical
        # paths. Preserve that path context as a distinct artifact while still
        # deduplicating an exact repeat of the same bytes at the same path.
        if relative_path and not zipfile.is_zipfile(source):
            logical_rel = _safe_relative(relative_path)
            existing_job = STORE.get_job(existing["id"], include_artifacts=True) or existing
            exact = next(
                (
                    artifact for artifact in existing_job.get("artifacts", [])
                    if artifact.get("relative_path") == logical_rel
                    and artifact.get("sha256") == source_sha
                ),
                None,
            )
            if exact is None:
                _assert_source_unchanged(source, source_signature, "duplicate source preflight")
                fresh = preflight_source(source, assume_settled=assume_settled)
                if not fresh["accepted"]:
                    raise ValueError("materialization_preflight_failed")
                job_id = existing["id"]
                job_root = STAGE_DIR / job_id
                job_root.mkdir(parents=True, exist_ok=True)
                added = _process_regular_file(
                    source,
                    job_id=job_id,
                    job_root=job_root,
                    manifest=_source_manifest(source),
                    relative_path=logical_rel,
                )
                refreshed = STORE.get_job(job_id, include_artifacts=True) or existing_job
                disposition, summary = _summarize_artifacts(refreshed.get("artifacts", []))
                prior_summary = dict(refreshed.get("summary") or {})
                STORE.finish_job(
                    job_id,
                    status="STAGED",
                    disposition=disposition,
                    summary={**prior_summary, **summary},
                )
                auto_resolve_job(STORE, job_id)
                STORE.queue_projection_job(
                    job_id,
                    reason="new logical path added to existing ingest source",
                )
                STORE.event(
                    job_id=job_id,
                    artifact_id=added[0]["id"] if added else None,
                    event_type="DUPLICATE_SOURCE_NEW_LOGICAL_PATH",
                    detail={"relative_path": logical_rel, "sha256": source_sha},
                )
                if decryption.get("secret_loaded"):
                    DECRYPTION_SECRETS.clear(source.name)
                return {"deduplicated": False, "job": STORE.get_job(job_id)}
        # An exact immutable-source revisit is a true no-op. Projection retries
        # already run through the bounded outbox/backoff path, and terminal
        # dead-letter recovery is explicit. Re-queuing or re-running automatic
        # delivery here would reset retry budgets on every scanner pass and can
        # turn an unchanged file left in /drop into an unbounded retry loop.
        refreshed = STORE.get_job(existing["id"]) or existing
        if decryption.get("secret_loaded"):
            DECRYPTION_SECRETS.clear(source.name)
        return {"deduplicated": True, "job": refreshed}

    try:
        manifest = _source_manifest(source)
    except Exception:
        if decryption.get("secret_loaded"):
            DECRYPTION_SECRETS.clear(source.name)
        raise

    effective_project = (
        requested_project
        or _manifest_source_project(manifest)
        or inferred_project
    )

    if existing:
        job_id = existing["id"]
        job_root = STAGE_DIR / job_id
        job_root.mkdir(parents=True, exist_ok=True)
        STORE.reset_job_for_retry(
            job_id,
            source_path=str(source),
            source_project=effective_project,
            note=f"resume source sha256={source_sha}",
        )
    else:
        job_id = "ing_" + uuid.uuid4().hex
        job_root = STAGE_DIR / job_id
        job_root.mkdir(parents=True, exist_ok=False)
        STORE.create_job(
            job_id=job_id,
            source_name=source.name,
            source_path=str(source),
            source_sha256=source_sha,
            size_bytes=stat_result.st_size,
            source_project=effective_project,
        )

    try:
        # Recheck storage/permissions immediately before materialization.
        fresh = preflight_source(source, assume_settled=assume_settled)
        if not fresh["accepted"]:
            raise ValueError("materialization_preflight_failed: " + "; ".join(fresh["blockers"]))
        if zipfile.is_zipfile(source):
            artifacts = _process_zip(
                source, job_id=job_id, job_root=job_root, manifest=manifest
            )
        else:
            artifacts = _process_regular_file(
                source,
                job_id=job_id,
                job_root=job_root,
                manifest=manifest,
                relative_path=relative_path,
            )

        if not artifacts:
            raise ValueError("source contained no ingestible artifacts")

        artifacts = _link_learning_thor_screenshot_archives(
            job_id,
            artifacts,
        )
        disposition, summary = _summarize_artifacts(artifacts)

        _assert_source_unchanged(source, source_signature, "artifact staging")
        archive_dir = SOURCE_ARCHIVE_DIR / job_id
        archive_dir.mkdir(parents=True, exist_ok=True)
        archive_target = archive_dir / source.name
        _copy_source_archive_verified(source, archive_target, source_sha)
        _assert_source_unchanged(source, source_signature, "source archival")

        if manifest:
            (job_root / "resolved-manifest.json").write_text(
                json.dumps(manifest, indent=2, sort_keys=True), encoding="utf-8"
            )

        STORE.finish_job(
            job_id,
            status="STAGED",
            disposition=disposition,
            summary={
                **summary,
                "source_archive": str(archive_target),
                "authoritative_write_performed": False,
                "decryption": {
                    "required": bool(preflight.get("decryption", {}).get("required")),
                    "protocol": preflight.get("decryption", {}).get("protocol"),
                    "secret_persisted": False,
                    "plaintext_staged": bool(preflight.get("decryption", {}).get("required")),
                    "encrypted_original_archived": bool(preflight.get("decryption", {}).get("required")),
                },
            },
        )
        auto_resolve_job(STORE, job_id)
        STORE.queue_projection_job(
            job_id,
            reason="ingest source processing completed",
        )
        return {"deduplicated": False, "job": STORE.get_job(job_id)}
    except Exception as exc:
        try:
            cleanup_owned_work(STORE,job_id,job_root)
        except Exception:
            # Journal remains available for explicit recovery; never mask the
            # original source failure or leave a failed job marked processing.
            pass
        STORE.finish_job(
            job_id,
            status="FAILED",
            disposition="QUARANTINE",
            summary={"authoritative_write_performed": False, "decryption_secret_persisted": False},
            error=str(exc),
        )
        raise
    finally:
        if preflight.get("decryption", {}).get("secret_loaded"):
            DECRYPTION_SECRETS.clear(source.name)


def _scan_sources(source_name: str | None = None) -> list[Path]:
    if source_name is not None:
        name = str(source_name).strip()
        if not name or Path(name).name != name:
            raise ValueError("source must be a top-level drop filename")
        source = DROP_DIR / name
        if not source.exists():
            raise FileNotFoundError(name)
        if not _eligible_drop_source(source):
            raise ValueError("source is not an eligible top-level ingest file")
        return [source]
    return [
        source
        for source in sorted(DROP_DIR.iterdir(), key=lambda p: p.name.lower())
        if _eligible_drop_source(source)
    ]


def scan_drop(source_name: str | None = None) -> dict[str, Any]:
    if not SCAN_LOCK.acquire(blocking=False):
        return {"ok": False, "scan": "already_running", "processed": [], "errors": []}
    try:
        processed: list[dict[str, Any]] = []
        errors: list[dict[str, str]] = []
        skipped: list[dict[str, str]] = []
        now = time.time()
        for source in _scan_sources(source_name):
            try:
                st = source.stat()
                if now - st.st_mtime < SETTLE_SECONDS:
                    skipped.append({"source": source.name, "reason": "settle_window"})
                    continue
                result = process_source(source)
                processed.append(
                    {
                        "source": source.name,
                        "deduplicated": bool(result["deduplicated"]),
                        "job_id": result["job"]["id"],
                    }
                )
            except Exception as exc:
                errors.append({"source": source.name, "error": str(exc)})
        return {
            "ok": not errors,
            "scan": "completed",
            "source_filter": source_name,
            "processed": processed,
            "skipped": skipped,
            "errors": errors,
        }
    finally:
        SCAN_LOCK.release()


def _scan_task_public(task: dict[str, Any]) -> dict[str, Any]:
    return {
        "task_id": task["task_id"],
        "status": task["status"],
        "source": task.get("source"),
        "created_at_epoch": task["created_at_epoch"],
        "started_at_epoch": task.get("started_at_epoch"),
        "finished_at_epoch": task.get("finished_at_epoch"),
        "result": task.get("result"),
        "error": task.get("error"),
    }


def list_scan_tasks(limit: int = 20) -> list[dict[str, Any]]:
    limit = max(1, min(int(limit), 100))
    with SCAN_TASK_LOCK:
        tasks = sorted(
            SCAN_TASKS.values(),
            key=lambda item: item["created_at_epoch"],
            reverse=True,
        )[:limit]
        return [_scan_task_public(task) for task in tasks]


def get_scan_task(task_id: str) -> dict[str, Any] | None:
    with SCAN_TASK_LOCK:
        task = SCAN_TASKS.get(task_id)
        return _scan_task_public(task) if task else None


def start_scan_task(source_name: str | None = None) -> dict[str, Any]:
    # Validate the requested source synchronously so bad names return immediately.
    _scan_sources(source_name)
    if SCAN_LOCK.locked():
        raise RuntimeError("an ingest scan is already running")
    with SCAN_TASK_LOCK:
        if any(task["status"] in {"queued", "running"} for task in SCAN_TASKS.values()):
            raise RuntimeError("an ingest scan task is already running")
        task_id = "scan_" + uuid.uuid4().hex
        task = {
            "task_id": task_id,
            "status": "queued",
            "source": source_name,
            "created_at_epoch": time.time(),
            "started_at_epoch": None,
            "finished_at_epoch": None,
            "result": None,
            "error": None,
        }
        SCAN_TASKS[task_id] = task
        if len(SCAN_TASKS) > 100:
            old_ids = [
                item["task_id"]
                for item in sorted(SCAN_TASKS.values(), key=lambda x: x["created_at_epoch"])[:-100]
                if item["status"] not in {"queued", "running"}
            ]
            for old_id in old_ids:
                SCAN_TASKS.pop(old_id, None)

    def worker() -> None:
        with SCAN_TASK_LOCK:
            task["status"] = "running"
            task["started_at_epoch"] = time.time()
        try:
            result = scan_drop(source_name)
            with SCAN_TASK_LOCK:
                task["result"] = result
                task["status"] = "completed" if result.get("ok") else "failed"
                if not result.get("ok"):
                    task["error"] = "scan completed with errors"
        except Exception as exc:
            with SCAN_TASK_LOCK:
                task["status"] = "failed"
                task["error"] = str(exc)
        finally:
            with SCAN_TASK_LOCK:
                task["finished_at_epoch"] = time.time()

    threading.Thread(target=worker, name=f"msc-ingest-{task_id}", daemon=True).start()
    return _scan_task_public(task)


def _projection_failed_artifact_ids(payload: Any) -> list[str]:
    if not isinstance(payload, dict):
        return []
    return sorted({
        str(item.get("artifact_id") or "").strip()
        for item in (payload.get("errors") or [])
        if isinstance(item, dict)
        and str(item.get("artifact_id") or "").strip()
    })


def _dispatch_master_projection(item: dict[str, Any]) -> bool:
    job_id = str(item.get("job_id") or "").strip()
    generation = int(item.get("generation") or 1)
    if not job_id:
        return False
    if not MASTER_CALLBACK_URL or not MASTER_CALLBACK_TOKEN:
        return False
    payload = json.dumps(
        {
            "schema": "MSC-INGEST-MASTER-CAPTURE-1.0",
            "job_ids": [job_id],
            "reason": str(item.get("reason") or ""),
        },
        sort_keys=True,
    ).encode("utf-8")
    request = Request(
        MASTER_CALLBACK_URL,
        data=payload,
        method="POST",
        headers={
            "Accept": "application/json",
            "Content-Type": "application/json",
            "X-MSC-Internal-Token": MASTER_CALLBACK_TOKEN,
            "User-Agent": "MSC-Ingest/projection-outbox",
        },
    )
    try:
        with urlopen(request, timeout=30) as response:
            body = json.loads(
                response.read().decode("utf-8") or "{}"
            )
            ok = 200 <= int(response.status) < 300 and bool(body.get("ok"))
            STORE.record_projection_outbox_attempt(
                job_id,
                generation=generation,
                ok=ok,
                error="" if ok else json.dumps(body, sort_keys=True)[:4000],
                failed_artifact_ids=_projection_failed_artifact_ids(body),
            )
            return ok
    except HTTPError as exc:
        try:
            detail = exc.read().decode("utf-8") or str(exc)
        except Exception:
            detail = str(exc)
        try:
            error_payload = json.loads(detail)
        except (TypeError, ValueError, json.JSONDecodeError):
            error_payload = {}
        STORE.record_projection_outbox_attempt(
            job_id,
            generation=generation,
            ok=False,
            error=f"HTTP {exc.code}: {detail}"[:4000],
            failed_artifact_ids=_projection_failed_artifact_ids(
                error_payload
            ),
        )
        return False
    except Exception as exc:
        STORE.record_projection_outbox_attempt(
            job_id,
            generation=generation,
            ok=False,
            error=str(exc),
            failed_artifact_ids=[],
        )
        return False


class ProjectionOutboxThread(threading.Thread):
    def __init__(self) -> None:
        super().__init__(
            name="msc-ingest-master-projection-outbox",
            daemon=True,
        )

    def run(self) -> None:
        while not STOP.is_set():
            if MASTER_CALLBACK_URL and MASTER_CALLBACK_TOKEN:
                try:
                    for item in STORE.projection_outbox_due(limit=20):
                        if STOP.is_set():
                            break
                        _dispatch_master_projection(item)
                except Exception as exc:
                    STORE.event(
                        event_type="MASTER_PROJECTION_OUTBOX_ERROR",
                        detail={"error": str(exc)},
                    )
            STOP.wait(PROJECTION_OUTBOX_SECONDS)


class LegacyWorkflowBootstrapThread(threading.Thread):
    def __init__(self) -> None:
        super().__init__(
            name="msc-ingest-legacy-workflow-bootstrap",
            daemon=True,
        )

    def run(self) -> None:
        job_cursor = ""
        jobs_complete = False
        workflow_complete = False
        try:
            STORE.start_review_reconciliation_pass()
        except Exception as exc:
            print("MSC ingest reconciliation checkpoint unavailable: " + type(exc).__name__,flush=True)
            return
        for batch_no in range(1, LEGACY_BOOTSTRAP_MAX_BATCHES + 1):
            if STOP.is_set():
                return
            try:
                if not workflow_complete:
                    workflow = STORE.bootstrap_legacy_workflow_batch(
                        limit=LEGACY_BOOTSTRAP_BATCH_SIZE
                    )
                    workflow_complete = bool(workflow.get("complete"))
                else:
                    workflow = {
                        "inserted_workflow": 0,
                        "inserted_outbox": 0,
                        "complete": True,
                    }

                if not jobs_complete:
                    jobs = STORE.reconcile_jobs_checkpointed(
                        limit=LEGACY_RECONCILE_JOB_BATCH_SIZE,
                    )
                    job_cursor = str(jobs.get("last_id") or job_cursor)
                    jobs_complete = bool(jobs.get("complete"))
                else:
                    jobs = {
                        "reconciled": 0,
                        "last_id": job_cursor,
                        "complete": True,
                    }
            except Exception as exc:
                print(
                    "MSC ingest legacy bootstrap stopped after error: "
                    + str(exc),
                    flush=True,
                )
                return

            complete = workflow_complete and jobs_complete
            if batch_no == 1 or batch_no % 10 == 0 or complete:
                print(
                    "MSC ingest legacy bootstrap "
                    f"batch={batch_no} "
                    f"workflow+={workflow.get('inserted_workflow', 0)} "
                    f"outbox+={workflow.get('inserted_outbox', 0)} "
                    f"jobs={jobs.get('reconciled', 0)} "
                    f"complete={complete}",
                    flush=True,
                )

            if complete:
                return
            STOP.wait(0.05)

        print(
            "MSC ingest legacy bootstrap reached bounded batch limit "
            f"({LEGACY_BOOTSTRAP_MAX_BATCHES}); remaining legacy work "
            "will continue on a later restart or explicit reconciliation.",
            flush=True,
        )


class ScannerThread(threading.Thread):
    def __init__(self) -> None:
        super().__init__(name="msc-ingest-scanner", daemon=True)

    def run(self) -> None:
        while not STOP.is_set():
            try:
                scan_drop()
            except Exception as exc:
                STORE.event(event_type="SCANNER_ERROR", detail={"error": str(exc)})
            STOP.wait(SCAN_SECONDS)


def _json_body(handler: BaseHTTPRequestHandler) -> dict[str, Any]:
    raw_len = handler.headers.get("Content-Length", "0")
    try:
        length = int(raw_len)
    except ValueError:
        raise ValueError("invalid Content-Length")
    if length <= 0:
        return {}
    if length > 1024 * 1024:
        raise ValueError("request body too large")
    data = handler.rfile.read(length)
    obj = json.loads(data.decode("utf-8"))
    if not isinstance(obj, dict):
        raise ValueError("JSON body must be an object")
    return obj


class Handler(BaseHTTPRequestHandler):
    server_version = "MSCIngest/0.1"

    def log_message(self, fmt: str, *args: object) -> None:
        print(f"[ingest] {self.address_string()} {fmt % args}", flush=True)

    def _send(self, status: int, payload: dict[str, Any]) -> None:
        body = json.dumps(payload, sort_keys=True, default=str).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        path = parsed.path.rstrip("/") or "/"
        query = parse_qs(parsed.query)

        if path in {"/health", "/api/health"}:
            self._send(
                HTTPStatus.OK,
                {
                    "ok": True,
                    "service": "msc-ingest-node",
                    "version": "0.1.0",
                    "drop_dir": str(DROP_DIR),
                    "data_dir": str(DATA_DIR),
                    "queue": STORE.queue_counts(),
                    "limits": ingest_limits(),
                    "authoritative_writes": False,
                },
            )
            return

        if path == "/api/ingest/summary":
            self._send(
                HTTPStatus.OK,
                {
                    "ok": True,
                    "queue": STORE.queue_counts(),
                    "drop_dir": str(DROP_DIR),
                    "staging_dir": str(STAGE_DIR),
                    "mode": "AUTOMATIC_WITH_EXCEPTION_REVIEW",
                    "limits": ingest_limits(),
                },
            )
            return

        if path == "/api/ingest/workflow":
            try:
                limit = int(query.get("limit", ["100"])[0])
                offset = int(query.get("offset", ["0"])[0])
                include_history = str(
                    query.get("include_history", ["0"])[0]
                ).strip().lower() in {"1", "true", "yes", "on"}
                inventory = STORE.workflow_inventory(
                    include_history=include_history,
                    limit=limit,
                    offset=offset,
                )
            except (TypeError, ValueError) as exc:
                self._send(
                    HTTPStatus.BAD_REQUEST,
                    {
                        "ok": False,
                        "error": "invalid_workflow_inventory_request",
                        "detail": str(exc),
                    },
                )
                return
            self._send(
                HTTPStatus.OK,
                {
                    "ok": True,
                    "schema": "MSC-INGEST-WORKFLOW-1.0",
                    "summary": {
                        **STORE.workflow_counts(),
                        **STORE.projection_outbox_counts(),
                    },
                    **inventory,
                },
            )
            return

        if path == "/api/ingest/workflow-jobs":
            try:
                limit = int(query.get("limit", ["100"])[0])
                offset = int(query.get("offset", ["0"])[0])
                include_history = str(
                    query.get("include_history", ["0"])[0]
                ).strip().lower() in {"1", "true", "yes", "on"}
                inventory = STORE.workflow_job_inventory(
                    include_history=include_history,
                    limit=limit,
                    offset=offset,
                )
            except (TypeError, ValueError) as exc:
                self._send(
                    HTTPStatus.BAD_REQUEST,
                    {
                        "ok": False,
                        "error": "invalid_workflow_job_inventory_request",
                        "detail": str(exc),
                    },
                )
                return
            self._send(
                HTTPStatus.OK,
                {
                    "ok": True,
                    "schema": "MSC-INGEST-WORKFLOW-JOBS-1.0",
                    **inventory,
                },
            )
            return

        if path.startswith("/api/ingest/workflow/artifacts/"):
            artifact_id = path.rsplit("/", 1)[-1]
            workflow = STORE.workflow_for_artifact(artifact_id)
            if workflow is None:
                self._send(
                    HTTPStatus.NOT_FOUND,
                    {"ok": False, "error": "workflow_artifact_not_found"},
                )
                return
            self._send(
                HTTPStatus.OK,
                {
                    "ok": True,
                    "schema": "MSC-INGEST-WORKFLOW-1.0",
                    "workflow": workflow,
                },
            )
            return

        if path == "/api/ingest/projection-outbox":
            try:
                limit = int(query.get("limit", ["100"])[0])
                offset = int(query.get("offset", ["0"])[0])
                status = str(
                    query.get("status", [""])[0]
                ).strip() or None
                inventory = STORE.projection_outbox_inventory(
                    status=status,
                    limit=limit,
                    offset=offset,
                )
            except (TypeError, ValueError) as exc:
                self._send(
                    HTTPStatus.BAD_REQUEST,
                    {
                        "ok": False,
                        "error": "invalid_projection_outbox_request",
                        "detail": str(exc),
                    },
                )
                return
            self._send(
                HTTPStatus.OK,
                {
                    "ok": True,
                    "schema": "MSC-INGEST-PROJECTION-OUTBOX-1.0",
                    "summary": STORE.projection_outbox_counts(),
                    **inventory,
                },
            )
            return

        if path == "/api/ingest/preflight":
            source_name = query.get("source", [None])[0]
            try:
                self._send(HTTPStatus.OK, preflight_drop(source_name))
            except FileNotFoundError as exc:
                self._send(HTTPStatus.NOT_FOUND, {"ok": False, "error": "source_not_found", "source": str(exc)})
            except (OSError, ValueError, zipfile.BadZipFile) as exc:
                self._send(HTTPStatus.BAD_REQUEST, {"ok": False, "error": "preflight_failed", "detail": str(exc)})
            return

        if path == "/api/ingest/scan-tasks":
            try:
                limit = int(query.get("limit", ["20"])[0])
            except ValueError:
                limit = 20
            self._send(HTTPStatus.OK, {"ok": True, "tasks": list_scan_tasks(limit)})
            return

        if path.startswith("/api/ingest/scan-tasks/"):
            task_id = path.rsplit("/", 1)[-1]
            task = get_scan_task(task_id)
            if task is None:
                self._send(HTTPStatus.NOT_FOUND, {"ok": False, "error": "scan_task_not_found"})
            else:
                self._send(HTTPStatus.OK, {"ok": True, "task": task})
            return

        if path == "/api/ingest/jobs":
            status = query.get("status", [None])[0]
            try:
                limit = int(query.get("limit", ["100"])[0])
                offset = int(query.get("offset", ["0"])[0])
                inventory = STORE.job_inventory(
                    status=status,
                    limit=limit,
                    offset=offset,
                )
            except (TypeError, ValueError) as exc:
                self._send(
                    HTTPStatus.BAD_REQUEST,
                    {
                        "ok": False,
                        "error": "invalid_job_inventory_request",
                        "detail": str(exc),
                    },
                )
                return
            self._send(
                HTTPStatus.OK,
                {
                    "ok": True,
                    "schema": "MSC-INGEST-JOB-INVENTORY-1.0",
                    **inventory,
                },
            )
            return

        if path.startswith("/api/ingest/jobs/"):
            job_id = path.split("/")[-1]
            job = STORE.get_job(job_id)
            if not job:
                self._send(HTTPStatus.NOT_FOUND, {"ok": False, "error": "job_not_found"})
                return
            self._send(HTTPStatus.OK, {"ok": True, "job": job})
            return

        if path == "/api/ingest/events":
            job_id = query.get("job_id", [None])[0]
            self._send(HTTPStatus.OK, {"ok": True, "events": STORE.list_events(job_id=job_id)})
            return

        self._send(HTTPStatus.NOT_FOUND, {"ok": False, "error": "not_found", "path": path})

    def do_POST(self) -> None:
        parsed = urlparse(self.path)
        path = parsed.path.rstrip("/") or "/"
        try:
            body = _json_body(self)
        except (ValueError, json.JSONDecodeError) as exc:
            self._send(HTTPStatus.BAD_REQUEST, {"ok": False, "error": str(exc)})
            return

        if path == "/api/ingest/scan":
            source_name = body.get("source")
            if source_name is not None:
                source_name = str(source_name).strip() or None
            if bool(body.get("async")):
                try:
                    task = start_scan_task(source_name)
                    self._send(HTTPStatus.ACCEPTED, {"ok": True, "task": task})
                except FileNotFoundError as exc:
                    self._send(HTTPStatus.NOT_FOUND, {"ok": False, "error": "source_not_found", "source": str(exc)})
                except (RuntimeError, ValueError) as exc:
                    self._send(HTTPStatus.CONFLICT, {"ok": False, "error": "scan_not_started", "detail": str(exc)})
                return
            try:
                self._send(HTTPStatus.OK, scan_drop(source_name))
            except FileNotFoundError as exc:
                self._send(HTTPStatus.NOT_FOUND, {"ok": False, "error": "source_not_found", "source": str(exc)})
            except ValueError as exc:
                self._send(HTTPStatus.BAD_REQUEST, {"ok": False, "error": "scan_invalid", "detail": str(exc)})
            return

        parts = [p for p in path.split("/") if p]
        if len(parts) == 5 and parts[:3] == ["api", "ingest", "jobs"]:
            job_id = parts[3]
            action = parts[4]
            job = STORE.get_job(job_id, include_artifacts=False)
            if not job:
                self._send(HTTPStatus.NOT_FOUND, {"ok": False, "error": "job_not_found"})
                return
            if action == "approve":
                changed = STORE.update_job_status(job_id, "APPROVED", note=str(body.get("note", "")))
                self._send(HTTPStatus.OK, {"ok": changed, "job": STORE.get_job(job_id)})
                return
            if action == "reject":
                changed = STORE.update_job_status(job_id, "REJECTED", note=str(body.get("note", "")))
                self._send(HTTPStatus.OK, {"ok": changed, "job": STORE.get_job(job_id)})
                return
            if action == "projection-retry":
                try:
                    item = STORE.projection_outbox_retry(job_id)
                    self._send(
                        HTTPStatus.OK,
                        {
                            "ok": True,
                            "schema": "MSC-INGEST-PROJECTION-OUTBOX-1.0",
                            "outbox": item,
                            "job": STORE.get_job(job_id),
                        },
                    )
                except KeyError:
                    self._send(
                        HTTPStatus.NOT_FOUND,
                        {"ok": False, "error": "job_not_found"},
                    )
                return

        if len(parts) == 5 and parts[:3] == ["api", "ingest", "artifacts"]:
            artifact_id = parts[3]
            action = parts[4]
            if action == "workflow":
                try:
                    item = STORE.transition_artifact_workflow(
                        artifact_id,
                        stage=str(body.get("stage") or "").strip(),
                        work_state=str(body.get("work_state") or "").strip(),
                        reason=str(body.get("reason") or ""),
                        error=str(body.get("error") or ""),
                        delta_hash=str(body.get("delta_hash") or "").strip() or None,
                    )
                    self._send(
                        HTTPStatus.OK,
                        {
                            "ok": True,
                            "schema": "MSC-INGEST-WORKFLOW-1.0",
                            "workflow": item,
                        },
                    )
                except KeyError:
                    self._send(
                        HTTPStatus.NOT_FOUND,
                        {"ok": False, "error": "artifact_not_found"},
                    )
                except (TypeError, ValueError) as exc:
                    self._send(
                        HTTPStatus.BAD_REQUEST,
                        {
                            "ok": False,
                            "error": "workflow_transition_rejected",
                            "detail": str(exc),
                        },
                    )
                return
            if action == "recycle":
                try:
                    max_recycles = body.get("max_recycles")
                    item = STORE.request_artifact_recycle(
                        artifact_id,
                        reason=str(body.get("reason") or "owner-requested recycle"),
                        delta_hash=str(body.get("delta_hash") or "").strip() or None,
                        max_recycles=(
                            int(max_recycles)
                            if max_recycles is not None
                            else None
                        ),
                    )
                    self._send(
                        HTTPStatus.OK,
                        {
                            "ok": True,
                            "schema": "MSC-INGEST-WORKFLOW-1.0",
                            "workflow": item,
                        },
                    )
                except KeyError:
                    self._send(
                        HTTPStatus.NOT_FOUND,
                        {"ok": False, "error": "artifact_not_found"},
                    )
                except (TypeError, ValueError) as exc:
                    self._send(
                        HTTPStatus.CONFLICT,
                        {
                            "ok": False,
                            "error": "artifact_recycle_rejected",
                            "detail": str(exc),
                        },
                    )
                return
            if action == "approve":
                changed = STORE.update_artifact_status(
                    artifact_id,
                    status="APPROVED",
                    disposition="APPROVED_FOR_DOWNSTREAM_IMPORT",
                    note=str(body.get("note", "")),
                )
                self._send(HTTPStatus.OK if changed else HTTPStatus.NOT_FOUND, {"ok": changed})
                return
            if action == "reject":
                changed = STORE.update_artifact_status(
                    artifact_id,
                    status="REJECTED",
                    disposition="REJECTED",
                    note=str(body.get("note", "")),
                )
                self._send(HTTPStatus.OK if changed else HTTPStatus.NOT_FOUND, {"ok": changed})
                return

        self._send(HTTPStatus.NOT_FOUND, {"ok": False, "error": "not_found", "path": path})


def _stop(_signum: int, _frame: object) -> None:
    STOP.set()


def main() -> None:
    signal.signal(signal.SIGTERM, _stop)
    signal.signal(signal.SIGINT, _stop)

    scanner = ScannerThread() if AUTO_SCAN else None
    if scanner is not None:
        scanner.start()

    projection_outbox = ProjectionOutboxThread()
    projection_outbox.start()

    server = ThreadingHTTPServer((HOST, PORT), Handler)
    server.daemon_threads = True
    server.timeout = 1
    print(
        f"MSC Ingest Node 0.1 listening on http://{HOST}:{PORT} "
        f"drop={DROP_DIR} data={DATA_DIR} auto_scan={AUTO_SCAN}",
        flush=True,
    )
    try:
        while not STOP.is_set():
            server.handle_request()
    finally:
        server.server_close()
        STOP.set()
        if scanner is not None:
            scanner.join(timeout=2)
        projection_outbox.join(timeout=2)


if __name__ == "__main__":
    main()
