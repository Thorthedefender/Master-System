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
from urllib.parse import parse_qs, urlparse

from msc_ingest_auto import auto_resolve_job
from msc_ingest_classifier import classify_artifact, parse_manifest_bytes
from msc_ingest_package import parse_learning_thor_package, verify_manifest_artifact
from msc_ingest_store import IngestStore
from msc_ingest_secrets import IngestSecretVault
from msc_multimodal_metadata import analyze_artifact, modality_for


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

MANIFEST_NAMES = {"_msc_ingest.json", "msc_ingest.json"}

for directory in (DROP_DIR, DATA_DIR, STAGE_DIR, SOURCE_ARCHIVE_DIR):
    directory.mkdir(parents=True, exist_ok=True)

STORE = IngestStore(DB_PATH)
DECRYPTION_SECRETS = IngestSecretVault(default_ttl=DECRYPTION_SECRET_TTL)
SCAN_LOCK = threading.Lock()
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
    required_with_margin = int(max(0, required_bytes) * PREFLIGHT_STORAGE_MARGIN)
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
    return DECRYPTION_SECRETS.peek(source.name)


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
                        if int(info.file_size) <= 2 * 1024 * 1024:
                            if (info.flag_bits & 0x1) and not secret:
                                manifest["parseable"] = None
                            else:
                                try:
                                    parse_manifest_bytes(zf.read(info))
                                    manifest["parseable"] = True
                                except Exception:
                                    manifest["parseable"] = False
                        else:
                            manifest["parseable"] = False
                    continue
                suffix = PurePosixPath(rel).suffix.lower() or "(none)"
                extension_counts[suffix] = extension_counts.get(suffix, 0) + 1
                modality = modality_for("", rel)
                modality_counts[modality] = modality_counts.get(modality, 0) + 1

            if len(infos) > MAX_ARCHIVE_MEMBERS:
                blockers.append(f"archive member count {len(infos)} exceeds limit {MAX_ARCHIVE_MEMBERS}")
            if total_unpacked > MAX_UNPACKED_BYTES:
                blockers.append(f"archive unpacked size {total_unpacked} exceeds limit {MAX_UNPACKED_BYTES}")
            if oversized_members:
                blockers.append(f"{oversized_members} archive member(s) exceed per-file limit {MAX_FILE_BYTES}")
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
            if unsafe_paths:
                blockers.append(f"{unsafe_paths} archive member path(s) are unsafe")
            if symlinks:
                warnings.append(f"{symlinks} archive symlink member(s) will be skipped")
            if manifest_candidates > 1:
                warnings.append(f"{manifest_candidates} ingest manifest candidates found; first matching manifest is used")
            if manifest["present"] and manifest["parseable"] is False:
                blockers.append("ingest manifest is present but cannot be safely parsed")

            ratio = (float(total_unpacked) / float(stat_result.st_size)) if stat_result.st_size else None
            archive = {
                "member_count": len(infos),
                "file_member_count": len(files),
                "total_unpacked_bytes": total_unpacked,
                "largest_member_bytes": largest,
                "encrypted_members": encrypted,
                "symlink_members": symlinks,
                "unsafe_path_members": unsafe_paths,
                "oversized_members": oversized_members,
                "compression_ratio": round(ratio, 3) if ratio is not None else None,
                "decryption_protocol": decryption["protocol"],
                "decryption_secret_loaded": decryption["secret_loaded"],
            }
            storage = _storage_state(stat_result.st_size + total_unpacked)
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
                    parse_manifest_bytes(candidate.read_bytes())
                    manifest["parseable"] = True
                except Exception:
                    manifest["parseable"] = False
                break
        if stat_result.st_size > MAX_FILE_BYTES:
            blockers.append(f"source size {stat_result.st_size} exceeds direct-file limit {MAX_FILE_BYTES}")
        if manifest["present"] and manifest["parseable"] is False:
            blockers.append("sidecar ingest manifest is present but cannot be parsed")
        suffix = source.suffix.lower() or "(none)"
        extension_counts[suffix] = 1
        modality_counts[modality_for("", source.name)] = 1
        # Regular files are materialized into staging and then source-archived.
        storage = _storage_state(stat_result.st_size * 2)

    if not settled:
        warnings.append(
            f"source is still within the settle window ({age_seconds:.1f}s < {SETTLE_SECONDS:.1f}s)"
        )
    if not storage["sufficient"]:
        blockers.append(
            "insufficient free space in ingest data storage for staged data + source archive + safety margin"
        )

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
        items = [
            preflight_source(source)
            for source in sorted(DROP_DIR.iterdir(), key=lambda p: p.name.lower())
            if _eligible_drop_source(source)
        ]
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


def _safe_relative(name: str) -> str:
    name = name.replace("\\", "/")
    path = PurePosixPath(name)
    if path.is_absolute():
        raise ValueError(f"absolute path rejected: {name}")
    parts = []
    for part in path.parts:
        if part in ("", "."):
            continue
        if part == "..":
            raise ValueError(f"path traversal rejected: {name}")
        if "\x00" in part:
            raise ValueError("NUL byte in path")
        parts.append(part)
    if not parts:
        raise ValueError("empty artifact path")
    return "/".join(parts)


def _is_zip_symlink(info: zipfile.ZipInfo) -> bool:
    mode = (info.external_attr >> 16) & 0o170000
    return mode == stat.S_IFLNK


def _manifest_artifact_index(manifest: dict[str, Any]) -> dict[str, dict[str, Any]]:
    cached = manifest.get("_artifact_index")
    if isinstance(cached, dict):
        return cached

    index: dict[str, dict[str, Any]] = {}
    for item in manifest.get("artifacts") or []:
        if not isinstance(item, dict):
            continue
        item_path = item.get("path")
        if not isinstance(item_path, str):
            continue
        normalized = item_path.replace("\\", "/").strip("/")
        if normalized:
            index.setdefault(normalized, item)
    manifest["_artifact_index"] = index
    return index


def _persistable_manifest(manifest: dict[str, Any]) -> dict[str, Any]:
    """Return manifest data without private runtime-only acceleration state."""
    return {
        key: value
        for key, value in manifest.items()
        if not str(key).startswith("_")
    }


def _manifest_hints(manifest: Optional[dict[str, Any]], relative_path: str) -> dict[str, Any]:
    if not manifest:
        return {}

    hints: dict[str, Any] = {}
    defaults = manifest.get("defaults")
    if isinstance(defaults, dict):
        hints.update(defaults)

    if manifest.get("person_ref") and "person_ref" not in hints:
        hints["person_ref"] = manifest["person_ref"]

    normalized = str(relative_path or "").replace("\\", "/").strip("/")
    item = _manifest_artifact_index(manifest).get(normalized)
    if isinstance(item, dict):
        hints.update(item)
    return hints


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
            return parse_manifest_bytes(candidate.read_bytes())
    return None


def _read_zip_manifest(source: Path) -> Optional[dict[str, Any]]:
    secret = _zip_secret(source)
    with _open_zip(source, secret) as zf:
        infos = zf.infolist()
        if len(infos) > MAX_ARCHIVE_MEMBERS:
            raise ValueError(f"archive has too many members: {len(infos)} > {MAX_ARCHIVE_MEMBERS}")
        total = sum(max(0, int(i.file_size)) for i in infos if not i.is_dir())
        if total > MAX_UNPACKED_BYTES:
            raise ValueError(f"archive expands beyond limit: {total} > {MAX_UNPACKED_BYTES}")
        for info in infos:
            if info.is_dir():
                continue
            rel = _safe_relative(info.filename)
            if rel.lower() in MANIFEST_NAMES:
                if info.file_size > 2 * 1024 * 1024:
                    raise ValueError("ingest manifest is too large")
                if (info.flag_bits & 0x1) and not secret:
                    raise ValueError("encrypted ingest manifest requires a temporary decryption passphrase")
                try:
                    return parse_manifest_bytes(zf.read(info))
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


def _manifest_package_summary(manifest: Optional[dict[str, Any]]) -> Optional[dict[str, Any]]:
    if not manifest:
        return None
    package = manifest.get("package")
    if not isinstance(package, dict):
        return None
    defaults = manifest.get("defaults")
    trusted = bool(
        isinstance(defaults, dict)
        and defaults.get("trusted_package_manifest")
    )
    return {
        "kind": package.get("kind"),
        "version": package.get("version"),
        "trusted_package_manifest": trusted,
        "raw_project_file_count": int(package.get("raw_project_file_count") or 0),
        "raw_screenshot_count": int(package.get("raw_screenshot_count") or 0),
        "historical_raw_screenshot_pixels_present": bool(
            package.get("historical_raw_screenshot_pixels_present")
        ),
        "metadata_only_member_count": len(
            package.get("metadata_only_members")
            if isinstance(package.get("metadata_only_members"), list)
            else []
        ),
    }


def _stream_to_work(
    stream: BinaryIO,
    work_target: Path,
    *,
    size_limit: int = MAX_FILE_BYTES,
) -> tuple[str, int, str]:
    work_target.parent.mkdir(parents=True, exist_ok=True)
    h = hashlib.sha256()
    size = 0
    sample = bytearray()
    with work_target.open("wb") as out:
        while True:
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
    sample_text = bytes(sample).decode("utf-8", errors="ignore")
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

    # Resume an interrupted job without duplicating already verified artifacts.
    existing = STORE.artifact_by_identity(job_id, relative_path, sha256)
    if existing:
        staged_value = existing.get("staged_path")
        staged = Path(staged_value) if staged_value else None
        if staged and staged.is_file() and sha256_file(staged) == sha256:
            work_path.unlink(missing_ok=True)
            STORE.event(
                job_id=job_id,
                artifact_id=existing["id"],
                event_type="ARTIFACT_RESUME_VERIFIED",
                detail={"relative_path": relative_path, "sha256": sha256},
            )
            return existing
        target = staged if staged else _stage_target(job_root, classification.proposed_route, relative_path)
        target.parent.mkdir(parents=True, exist_ok=True)
        os.replace(work_path, target)
        return STORE.restage_artifact(existing["id"], str(target), note="verified source bytes restaged after interrupted job")

    target = _stage_target(job_root, classification.proposed_route, relative_path)
    target.parent.mkdir(parents=True, exist_ok=True)

    if target.exists():
        target = target.with_name(f"{target.stem}__{sha256[:10]}{target.suffix}")
    os.replace(work_path, target)

    multimodal = analyze_artifact(
        relative_path,
        media_type=classification.media_type,
        size_bytes=size_bytes,
        sample_text=sample_text,
    )
    artifact_metadata = dict(metadata or {})
    artifact_metadata["multimodal"] = multimodal
    if hints:
        package_keys = (
            "trusted_package_manifest", "package_version", "project_relative_path",
            "era", "artifact_class", "source_tier", "ellie_side_evidence",
            "thor_growth_evidence", "raw_source", "related_person_refs",
            "evidence_credit", "evidence_group_sha256", "duplicate_group_size",
            "duplicate_paths", "duplicate_group_canonical_path", "notes",
            "canonical_reference_paths", "canonical_decode_available", "project_scoped",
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
    STORE.add_artifact(artifact)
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
            "trusted_package_manifest": bool(hints.get("trusted_package_manifest")),
            "artifact_class": hints.get("artifact_class"),
            "related_person_refs": list(hints.get("related_person_refs") or []),
            "canonical_decode_available": bool(hints.get("canonical_decode_available")),
            "supersession_deferred_until_source_preserved": bool(hints.get("trusted_package_manifest")),
        },
    )
    return artifact


def _process_regular_file(
    source: Path,
    *,
    job_id: str,
    job_root: Path,
    manifest: Optional[dict[str, Any]],
    relative_path: Optional[str] = None,
) -> list[dict[str, Any]]:
    rel = _safe_relative(relative_path or source.name)
    work = job_root / ".work" / rel
    with source.open("rb") as stream:
        digest, size, sample = _stream_to_work(stream, work)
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
    encrypted_count = 0
    with _open_zip(source, secret) as zf:
        infos = zf.infolist()
        if len(infos) > MAX_ARCHIVE_MEMBERS:
            raise ValueError(f"archive has too many members: {len(infos)}")
        total = sum(max(0, int(i.file_size)) for i in infos if not i.is_dir())
        if total > MAX_UNPACKED_BYTES:
            raise ValueError(f"archive expands beyond limit: {total}")

        for info in infos:
            if info.is_dir():
                continue
            if _is_zip_symlink(info):
                STORE.event(
                    job_id=job_id,
                    event_type="ARCHIVE_MEMBER_REJECTED",
                    detail={"path": info.filename, "reason": "symlink"},
                )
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
                if not secret:
                    raise ValueError(f"encrypted archive member requires a temporary decryption passphrase: {rel}")
            if info.file_size > MAX_FILE_BYTES:
                raise ValueError(f"archive member exceeds size limit: {rel}")

            work = job_root / ".work" / rel
            try:
                with zf.open(info, "r") as stream:
                    digest, size, sample = _stream_to_work(stream, work)
            except (RuntimeError, pyzipper.BadZipFile) as exc:
                raise ValueError(f"archive member decryption failed: {rel}") from exc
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
                    },
                )
            )
    return results


def _release_superseded_staging(artifact_ids: list[str], *, winner_job_id: str) -> dict[str, int]:
    stage_root = STAGE_DIR.resolve()
    released = 0
    missing = 0
    unsafe = 0
    errors = 0
    affected_job_ids: set[str] = set()

    for artifact_id in artifact_ids:
        artifact = STORE.get_artifact(artifact_id)
        if not artifact:
            missing += 1
            continue
        job_id = str(artifact.get("job_id") or "").strip()
        if job_id:
            affected_job_ids.add(job_id)
        staged_value = artifact.get("staged_path")
        if not staged_value:
            missing += 1
            continue

        try:
            staged = Path(str(staged_value)).resolve()
            staged.relative_to(stage_root)
        except (OSError, ValueError):
            unsafe += 1
            STORE.event(
                job_id=artifact.get("job_id"),
                artifact_id=artifact_id,
                event_type="SUPERSEDED_STAGING_RELEASE_SKIPPED",
                detail={
                    "winner_job_id": winner_job_id,
                    "staged_path": str(staged_value),
                    "reason": "staged path is outside ingest staging root",
                },
            )
            continue

        try:
            staged.unlink(missing_ok=True)
            STORE.clear_artifact_staged_path(
                artifact_id,
                note=f"superseded by trusted package job {winner_job_id}; source archive retained",
            )
            released += 1
            parent = staged.parent
            while parent != stage_root and stage_root in parent.parents:
                try:
                    parent.rmdir()
                except OSError:
                    break
                parent = parent.parent
        except OSError as exc:
            errors += 1
            STORE.event(
                job_id=artifact.get("job_id"),
                artifact_id=artifact_id,
                event_type="SUPERSEDED_STAGING_RELEASE_FAILED",
                detail={
                    "winner_job_id": winner_job_id,
                    "staged_path": str(staged_value),
                    "error": str(exc),
                },
            )

    return {
        "released": released,
        "missing": missing,
        "unsafe": unsafe,
        "errors": errors,
        "affected_job_ids": sorted(affected_job_ids),
    }


def cleanup_superseded_staging(*, limit: int = 5000) -> dict[str, Any]:
    rows = STORE.list_superseded_with_staging(limit=limit)
    artifact_ids = [
        str(row.get("id") or "")
        for row in rows
        if str(row.get("id") or "").strip()
    ]
    release = _release_superseded_staging(
        artifact_ids,
        winner_job_id="startup-maintenance",
    )
    detail = {
        "candidates": len(artifact_ids),
        **release,
        "source_archives_retained": True,
        "authoritative_write_performed": False,
    }
    STORE.event(
        event_type="SUPERSEDED_STAGING_MAINTENANCE_COMPLETED",
        detail=detail,
    )
    return detail


def _reconcile_trusted_package_supersession(
    manifest: Optional[dict[str, Any]],
    artifacts: list[dict[str, Any]],
    *,
    winner_job_id: str,
) -> dict[str, Any]:
    if not manifest:
        return {
            "trusted_package": False,
            "superseded": 0,
            "released": 0,
            "superseded_artifact_ids": [],
        }

    package = manifest.get("package")
    defaults = manifest.get("defaults")
    trusted = bool(
        isinstance(defaults, dict)
        and defaults.get("trusted_package_manifest")
        and isinstance(package, dict)
    )
    if not trusted:
        return {"trusted_package": False, "superseded": 0, "released": 0}

    superseded: list[str] = []
    artifact_winners = 0
    for artifact in artifacts:
        hints = _manifest_hints(manifest, str(artifact.get("relative_path") or ""))
        if not hints.get("trusted_package_manifest"):
            continue
        retired = STORE.supersede_unresolved_by_sha(
            str(artifact["sha256"]),
            winner_artifact_id=str(artifact["id"]),
            winner_job_id=winner_job_id,
            reconcile_affected=False,
        )
        if retired:
            artifact_winners += 1
            superseded.extend(retired)

    control_winners = 0
    metadata_only = package.get("metadata_only_members")
    if isinstance(metadata_only, list):
        for item in metadata_only:
            if not isinstance(item, dict):
                continue
            digest = str(item.get("sha256") or "").strip().lower()
            control_path = str(item.get("path") or "").strip()
            if len(digest) != 64 or not control_path:
                continue
            retired = STORE.supersede_unresolved_by_trusted_control(
                digest,
                winner_job_id=winner_job_id,
                control_path=control_path,
                reconcile_affected=False,
            )
            if retired:
                control_winners += 1
                superseded.extend(retired)

    unique_superseded = sorted(set(superseded))
    release = _release_superseded_staging(
        unique_superseded,
        winner_job_id=winner_job_id,
    )
    affected_jobs = list(release.get("affected_job_ids") or [])
    for affected_job_id in affected_jobs:
        STORE.reconcile_job(str(affected_job_id))

    detail = {
        "trusted_package": True,
        "winner_job_id": winner_job_id,
        "artifact_winners": artifact_winners,
        "metadata_control_winners": control_winners,
        "superseded": len(unique_superseded),
        "legacy_jobs_reconciled": len(affected_jobs),
        "staging_release": release,
        "source_archive_retained": True,
        "authoritative_write_performed": False,
    }
    STORE.event(
        job_id=winner_job_id,
        event_type="TRUSTED_PACKAGE_RECONCILIATION_COMPLETED",
        detail=detail,
    )
    return {
        "trusted_package": True,
        "superseded": len(unique_superseded),
        "released": int(release.get("released") or 0),
        "release_errors": int(release.get("errors") or 0),
        "legacy_jobs_reconciled": len(affected_jobs),
        "superseded_artifact_ids": unique_superseded,
        "source_archive_retained": True,
    }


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


def process_source(source: Path, *, assume_settled: bool = False, relative_path: Optional[str] = None) -> dict[str, Any]:
    stat_result = source.stat()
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
            return {"deduplicated": True, "job": existing}
        raise ValueError("preflight blocked: " + "; ".join(preflight["blockers"]))

    if not preflight["accepted"]:
        if decryption.get("secret_loaded"):
            DECRYPTION_SECRETS.clear(source.name)
        raise ValueError("preflight blocked: " + "; ".join(preflight["blockers"]))

    source_sha = sha256_file(source)
    _assert_source_unchanged(source, source_signature, "source hashing")
    existing = STORE.job_by_sha(source_sha)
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
                job_id = existing["id"]
                job_root = STAGE_DIR / job_id
                job_root.mkdir(parents=True, exist_ok=True)
                added = _process_regular_file(
                    source,
                    job_id=job_id,
                    job_root=job_root,
                    manifest=None,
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
                STORE.event(
                    job_id=job_id,
                    artifact_id=added[0]["id"] if added else None,
                    event_type="DUPLICATE_SOURCE_NEW_LOGICAL_PATH",
                    detail={"relative_path": logical_rel, "sha256": source_sha},
                )
                if decryption.get("secret_loaded"):
                    DECRYPTION_SECRETS.clear(source.name)
                return {"deduplicated": False, "job": STORE.get_job(job_id)}
        if decryption.get("secret_loaded"):
            DECRYPTION_SECRETS.clear(source.name)
        return {"deduplicated": True, "job": existing}

    try:
        manifest = _source_manifest(source)
    except Exception:
        if decryption.get("secret_loaded"):
            DECRYPTION_SECRETS.clear(source.name)
        raise

    if existing:
        job_id = existing["id"]
        job_root = STAGE_DIR / job_id
        job_root.mkdir(parents=True, exist_ok=True)
        STORE.reset_job_for_retry(
            job_id,
            source_path=str(source),
            source_project=_manifest_source_project(manifest),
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
            source_project=_manifest_source_project(manifest),
        )

    try:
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

        disposition, summary = _summarize_artifacts(artifacts)

        _assert_source_unchanged(source, source_signature, "artifact staging")
        archive_dir = SOURCE_ARCHIVE_DIR / job_id
        archive_dir.mkdir(parents=True, exist_ok=True)
        archive_target = archive_dir / source.name
        _copy_source_archive_verified(source, archive_target, source_sha)
        _assert_source_unchanged(source, source_signature, "source archival")

        if manifest:
            (job_root / "resolved-manifest.json").write_text(
                json.dumps(_persistable_manifest(manifest), indent=2, sort_keys=True),
                encoding="utf-8",
            )

        STORE.finish_job(
            job_id,
            status="STAGED",
            disposition=disposition,
            summary={
                **summary,
                "source_archive": str(archive_target),
                "package": _manifest_package_summary(manifest),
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
        try:
            reconciliation = _reconcile_trusted_package_supersession(
                manifest,
                artifacts,
                winner_job_id=job_id,
            )
            if reconciliation.get("trusted_package"):
                STORE.merge_job_summary(
                    job_id,
                    {"trusted_package_reconciliation": reconciliation},
                )
        except Exception as exc:
            STORE.event(
                job_id=job_id,
                event_type="TRUSTED_PACKAGE_RECONCILIATION_FAILED",
                detail={
                    "error": str(exc),
                    "source_archive": str(archive_target),
                    "job_remains_valid": True,
                    "authoritative_write_performed": False,
                },
            )
        auto_resolve_job(STORE, job_id)
        return {"deduplicated": False, "job": STORE.get_job(job_id)}
    except Exception as exc:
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
            except ValueError:
                limit = 100
            try:
                offset = int(query.get("offset", ["0"])[0])
            except ValueError:
                offset = 0
            page_limit = max(1, min(limit, 500))
            offset = max(0, offset)
            jobs = STORE.list_jobs(status=status, limit=page_limit, offset=offset)
            has_more = len(jobs) == page_limit
            self._send(
                HTTPStatus.OK,
                {
                    "ok": True,
                    "jobs": jobs,
                    "page": {
                        "limit": page_limit,
                        "offset": offset,
                        "returned": len(jobs),
                        "has_more": has_more,
                        "next_offset": offset + len(jobs) if has_more else None,
                    },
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

        if len(parts) == 5 and parts[:3] == ["api", "ingest", "artifacts"]:
            artifact_id = parts[3]
            action = parts[4]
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

    try:
        cleanup = cleanup_superseded_staging()
        if cleanup.get("candidates"):
            print(
                "MSC ingest startup cleanup: "
                f"{cleanup.get('released', 0)}/{cleanup.get('candidates', 0)} "
                "superseded staging payload(s) released",
                flush=True,
            )
    except Exception as exc:
        print(f"MSC ingest startup cleanup failed safely: {exc}", flush=True)

    scanner = ScannerThread() if AUTO_SCAN else None
    if scanner is not None:
        scanner.start()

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


if __name__ == "__main__":
    main()
