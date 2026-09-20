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
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path, PurePosixPath
from typing import Any, BinaryIO, Optional
from urllib.parse import parse_qs, urlparse

from msc_ingest_classifier import classify_artifact, parse_manifest_bytes
from msc_ingest_store import IngestStore
from msc_multimodal_metadata import analyze_artifact


HOST = os.getenv("MSC_INGEST_HOST", "0.0.0.0")
PORT = int(os.getenv("MSC_INGEST_PORT", "8085"))
DROP_DIR = Path(os.getenv("MSC_INGEST_DROP_DIR", "/drop"))
DATA_DIR = Path(os.getenv("MSC_INGEST_DATA_DIR", "/data"))
STAGE_DIR = DATA_DIR / "staged"
SOURCE_ARCHIVE_DIR = DATA_DIR / "source-archive"
DB_PATH = DATA_DIR / "ingest.sqlite3"

SCAN_SECONDS = max(1.0, float(os.getenv("MSC_INGEST_SCAN_SECONDS", "5")))
SETTLE_SECONDS = max(0.0, float(os.getenv("MSC_INGEST_SETTLE_SECONDS", "3")))
MAX_FILE_BYTES = int(os.getenv("MSC_INGEST_MAX_FILE_BYTES", str(512 * 1024 * 1024)))
MAX_ARCHIVE_MEMBERS = int(os.getenv("MSC_INGEST_MAX_ARCHIVE_MEMBERS", "5000"))
MAX_UNPACKED_BYTES = int(os.getenv("MSC_INGEST_MAX_UNPACKED_BYTES", str(2 * 1024 * 1024 * 1024)))

MANIFEST_NAMES = {"_msc_ingest.json", "msc_ingest.json"}

for directory in (DROP_DIR, DATA_DIR, STAGE_DIR, SOURCE_ARCHIVE_DIR):
    directory.mkdir(parents=True, exist_ok=True)

STORE = IngestStore(DB_PATH)
SCAN_LOCK = threading.Lock()
STOP = threading.Event()


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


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


def _manifest_hints(manifest: Optional[dict[str, Any]], relative_path: str) -> dict[str, Any]:
    if not manifest:
        return {}

    hints: dict[str, Any] = {}
    defaults = manifest.get("defaults")
    if isinstance(defaults, dict):
        hints.update(defaults)

    if manifest.get("person_ref") and "person_ref" not in hints:
        hints["person_ref"] = manifest["person_ref"]

    for item in manifest.get("artifacts") or []:
        if not isinstance(item, dict):
            continue
        item_path = item.get("path")
        if isinstance(item_path, str) and item_path.replace("\\", "/").strip("/") == relative_path:
            hints.update(item)
            break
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
    with zipfile.ZipFile(source) as zf:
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
                return parse_manifest_bytes(zf.read(info))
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
    classification = classify_artifact(relative_path, hints=hints, sample_text=sample_text)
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
        },
    )
    return artifact


def _process_regular_file(
    source: Path,
    *,
    job_id: str,
    job_root: Path,
    manifest: Optional[dict[str, Any]],
) -> list[dict[str, Any]]:
    rel = _safe_relative(source.name)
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
    with zipfile.ZipFile(source) as zf:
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
            if info.flag_bits & 0x1:
                raise ValueError(f"encrypted archive member rejected: {rel}")
            if info.file_size > MAX_FILE_BYTES:
                raise ValueError(f"archive member exceeds size limit: {rel}")

            work = job_root / ".work" / rel
            with zf.open(info, "r") as stream:
                digest, size, sample = _stream_to_work(stream, work)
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


def process_source(source: Path) -> dict[str, Any]:
    stat_result = source.stat()
    if not source.is_file():
        raise ValueError("source must be a regular file")
    if stat_result.st_size > MAX_FILE_BYTES and not zipfile.is_zipfile(source):
        raise ValueError(f"source exceeds direct-file size limit: {stat_result.st_size}")

    source_sha = sha256_file(source)
    existing = STORE.job_by_sha(source_sha)
    if existing:
        return {"deduplicated": True, "job": existing}

    manifest = _source_manifest(source)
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
                source, job_id=job_id, job_root=job_root, manifest=manifest
            )

        if not artifacts:
            raise ValueError("source contained no ingestible artifacts")

        disposition, summary = _summarize_artifacts(artifacts)

        archive_dir = SOURCE_ARCHIVE_DIR / job_id
        archive_dir.mkdir(parents=True, exist_ok=True)
        archive_target = archive_dir / source.name
        shutil.copy2(source, archive_target)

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
            },
        )
        return {"deduplicated": False, "job": STORE.get_job(job_id)}
    except Exception as exc:
        STORE.finish_job(
            job_id,
            status="FAILED",
            disposition="QUARANTINE",
            summary={"authoritative_write_performed": False},
            error=str(exc),
        )
        raise


def scan_drop() -> dict[str, Any]:
    if not SCAN_LOCK.acquire(blocking=False):
        return {"ok": True, "scan": "already_running", "processed": [], "errors": []}
    try:
        processed: list[dict[str, Any]] = []
        errors: list[dict[str, str]] = []
        now = time.time()
        for source in sorted(DROP_DIR.iterdir(), key=lambda p: p.name.lower()):
            if not source.is_file():
                continue
            lower = source.name.lower()
            if lower.startswith(".") or lower.endswith((".partial", ".tmp", ".crdownload")):
                continue
            if lower in MANIFEST_NAMES or lower.endswith(".ingest.json"):
                continue
            try:
                st = source.stat()
                if now - st.st_mtime < SETTLE_SECONDS:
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
        return {"ok": not errors, "processed": processed, "errors": errors}
    finally:
        SCAN_LOCK.release()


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
                    "mode": "STAGE_ONLY",
                },
            )
            return

        if path == "/api/ingest/jobs":
            status = query.get("status", [None])[0]
            try:
                limit = int(query.get("limit", ["100"])[0])
            except ValueError:
                limit = 100
            self._send(HTTPStatus.OK, {"ok": True, "jobs": STORE.list_jobs(status=status, limit=limit)})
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
            self._send(HTTPStatus.OK, scan_drop())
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

    scanner = ScannerThread()
    scanner.start()

    server = ThreadingHTTPServer((HOST, PORT), Handler)
    server.daemon_threads = True
    server.timeout = 1
    print(
        f"MSC Ingest Node 0.1 listening on http://{HOST}:{PORT} "
        f"drop={DROP_DIR} data={DATA_DIR}",
        flush=True,
    )
    try:
        while not STOP.is_set():
            server.handle_request()
    finally:
        server.server_close()
        STOP.set()
        scanner.join(timeout=2)


if __name__ == "__main__":
    main()
