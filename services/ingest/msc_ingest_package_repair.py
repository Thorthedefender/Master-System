"""Repair a split Learning Thor package from ingest-preserved sources.

This is deliberately narrow. It never infers package membership from content
similarity alone: the package summary + manifest must be present, the preserved
raw_project archive must match the manifest count/path/hash/size declarations,
and the rebuilt archive is sent back through the normal trusted-package parser.
"""
from __future__ import annotations

import hashlib
import json
import shutil
import uuid
import zipfile
from pathlib import Path, PurePosixPath
from typing import Any


_REQUIRED = {"01_file_manifest.jsonl", "04_package_summary.json"}
_OPTIONAL_CONTROLS = {
    "00_msc_ingest_readme.md",
    "02_historical_screenshot_provenance.md",
    "03_duplicate_report.md",
    "05_growth_fix_repair_conversation_supplement.md",
    "06_cross_era_conversation_supplement.md",
    "07_master_text_ingest.md",
}


def _zip_member_digest(
    archive: zipfile.ZipFile,
    info: zipfile.ZipInfo,
) -> tuple[int, str]:
    digest = hashlib.sha256()
    size = 0
    with archive.open(info, "r") as source:
        while True:
            chunk = source.read(1024 * 1024)
            if not chunk:
                break
            size += len(chunk)
            digest.update(chunk)
    return size, digest.hexdigest()


def _source_archive(job: dict[str, Any]) -> Path:
    summary = job.get("summary") if isinstance(job.get("summary"), dict) else {}
    path = Path(str(summary.get("source_archive") or ""))
    if not path.is_file():
        raise ValueError(
            f"preserved source archive missing for job {job.get('id')}"
        )
    return path


def _active_jobs(runtime: Any) -> list[dict[str, Any]]:
    """Load every active split-package source without a recent-jobs cutoff."""
    control_names = sorted(_REQUIRED | _OPTIONAL_CONTROLS)
    placeholders = ",".join("?" for _ in control_names)
    with runtime.STORE.connect() as c:
        rows = c.execute(
            f"""
            SELECT id
            FROM jobs
            WHERE UPPER(COALESCE(status, '')) NOT IN ('FAILED', 'SUPERSEDED')
              AND (
                LOWER(source_name) IN ({placeholders})
                OR LOWER(source_name) LIKE 'raw_project.%.zip'
              )
            ORDER BY updated_at DESC, id DESC
            """,
            control_names,
        ).fetchall()

    output = []
    for row in rows:
        detail = runtime.STORE.get_job(
            str(row["id"]),
            include_artifacts=False,
        )
        if isinstance(detail, dict):
            output.append(detail)
    return output


def _select_named_jobs(
    jobs: list[dict[str, Any]],
) -> tuple[dict[str, dict[str, Any]], dict[str, Any]]:
    controls: dict[str, dict[str, Any]] = {}
    raw_candidates = []
    for job in jobs:
        name = str(job.get("source_name") or "").strip()
        lower = name.lower()
        if lower in _REQUIRED | _OPTIONAL_CONTROLS:
            controls.setdefault(lower, job)
        if (
            lower in {"raw_project.folder.zip", "raw_project.zip"}
            or lower.startswith("raw_project.") and lower.endswith(".zip")
        ):
            raw_candidates.append(job)
    missing = sorted(_REQUIRED - set(controls))
    if missing:
        raise ValueError(
            "split Learning Thor repair requires preserved control source(s): "
            + ", ".join(missing)
        )
    if len(raw_candidates) != 1:
        raise ValueError(
            "split Learning Thor repair requires exactly one active "
            f"raw_project archive; found {len(raw_candidates)}"
        )
    return controls, raw_candidates[0]


def _manifest_rows(path: Path) -> list[dict[str, Any]]:
    rows = []
    for line in path.read_text(encoding="utf-8-sig").splitlines():
        if not line.strip():
            continue
        item = json.loads(line)
        if not isinstance(item, dict):
            raise ValueError("Learning Thor manifest row must be an object")
        rows.append(item)
    return rows


def _raw_relative(member: str) -> str:
    clean = str(member or "").replace("\\", "/").strip("/")
    lower = clean.lower()
    marker = "raw_project/"
    idx = lower.find(marker)
    if idx >= 0:
        clean = clean[idx + len(marker):]
    if not clean:
        raise ValueError("raw_project archive contains empty member path")
    path = PurePosixPath(clean)
    if path.is_absolute() or ".." in path.parts:
        raise ValueError(f"unsafe raw_project member path: {member}")
    return path.as_posix()


def inspect_learning_thor_split(runtime: Any) -> dict[str, Any]:
    controls, raw_job = _select_named_jobs(_active_jobs(runtime))
    manifest_path = _source_archive(controls["01_file_manifest.jsonl"])
    summary_path = _source_archive(controls["04_package_summary.json"])
    rows = _manifest_rows(manifest_path)
    summary = json.loads(summary_path.read_text(encoding="utf-8-sig"))
    if not isinstance(summary, dict):
        raise ValueError("Learning Thor package summary must be an object")
    version = str(summary.get("package_version") or "")
    if not version.startswith("MSC-LT-INGEST-"):
        raise ValueError("package summary is not an MSC Learning Thor ingest")
    expected_count = int(summary.get("raw_project_file_count") or 0)
    if expected_count <= 0 or expected_count != len(rows):
        raise ValueError(
            "package summary/manifest count mismatch: "
            f"summary={expected_count} manifest={len(rows)}"
        )

    raw_archive = _source_archive(raw_job)
    members: dict[str, dict[str, Any]] = {}
    with zipfile.ZipFile(raw_archive, "r") as zf:
        for info in zf.infolist():
            if info.is_dir():
                continue
            rel = _raw_relative(info.filename)
            if rel in members:
                raise ValueError(f"duplicate raw_project member path: {rel}")
            size_bytes, digest = _zip_member_digest(zf, info)
            members[rel] = {
                "source_member": info.filename,
                "size_bytes": size_bytes,
                "sha256": digest,
            }

    expected: dict[str, dict[str, Any]] = {}
    for row in rows:
        rel = str(row.get("relative_path") or "").replace("\\", "/").strip("/")
        if not rel:
            raise ValueError("Learning Thor manifest row missing relative_path")
        expected[rel] = row

    missing = sorted(set(expected) - set(members))
    extra = sorted(set(members) - set(expected))
    mismatches = []
    for rel in sorted(set(expected) & set(members)):
        row = expected[rel]
        member = members[rel]
        expected_sha = str(row.get("sha256") or "").lower()
        expected_size = int(row.get("size_bytes") or -1)
        if expected_sha != member["sha256"] or expected_size != member["size_bytes"]:
            mismatches.append(
                {
                    "relative_path": rel,
                    "expected_sha256": expected_sha,
                    "actual_sha256": member["sha256"],
                    "expected_size_bytes": expected_size,
                    "actual_size_bytes": member["size_bytes"],
                }
            )
    verified = (
        len(members) == expected_count
        and not missing
        and not extra
        and not mismatches
    )
    return {
        "ok": verified,
        "schema": "MSC-LT-SPLIT-PACKAGE-REPAIR-1.0",
        "package_version": version,
        "manifest_job_id": controls["01_file_manifest.jsonl"]["id"],
        "summary_job_id": controls["04_package_summary.json"]["id"],
        "raw_project_job_id": raw_job["id"],
        "raw_project_archive": str(raw_archive),
        "control_jobs": {
            name: job["id"] for name, job in sorted(controls.items())
        },
        "expected_raw_files": expected_count,
        "actual_raw_files": len(members),
        "missing": missing[:100],
        "extra": extra[:100],
        "mismatches": mismatches[:100],
        "verified": verified,
        "authoritative_write_performed": False,
    }


def repair_learning_thor_split(runtime: Any) -> dict[str, Any]:
    inspection = inspect_learning_thor_split(runtime)
    if not inspection["verified"]:
        raise ValueError(
            "split Learning Thor package failed verification; no repair performed"
        )

    jobs = _active_jobs(runtime)
    controls, raw_job = _select_named_jobs(jobs)
    raw_archive = _source_archive(raw_job)
    repair_id = "lt-repair-" + uuid.uuid4().hex
    repair_root = runtime.DATA_DIR / "incoming-package-repairs" / repair_id
    repair_root.mkdir(parents=True, exist_ok=False)
    package_name = "MSC_Learning_Thor_Repaired_Ingest.zip"
    package_path = repair_root / package_name
    package_root = "MSC_Learning_Thor_Ingest"

    try:
        with zipfile.ZipFile(package_path, "w", allowZip64=True) as out:
            # Preserve every recognized package-control source that is present.
            for lower_name, job in sorted(controls.items()):
                source = _source_archive(job)
                info = zipfile.ZipInfo(
                    f"{package_root}/{Path(source).name}",
                    date_time=(1980, 1, 1, 0, 0, 0),
                )
                info.compress_type = zipfile.ZIP_STORED
                info.create_system = 3
                info.external_attr = 0o100644 << 16
                with source.open("rb") as source_handle:
                    with out.open(info, "w", force_zip64=True) as target:
                        shutil.copyfileobj(
                            source_handle,
                            target,
                            length=1024 * 1024,
                        )

            with zipfile.ZipFile(raw_archive, "r") as raw:
                for member in sorted(
                    (info for info in raw.infolist() if not info.is_dir()),
                    key=lambda value: _raw_relative(value.filename).lower(),
                ):
                    rel = _raw_relative(member.filename)
                    info = zipfile.ZipInfo(
                        f"{package_root}/raw_project/{rel}",
                        date_time=(1980, 1, 1, 0, 0, 0),
                    )
                    info.compress_type = zipfile.ZIP_STORED
                    info.create_system = 3
                    info.external_attr = 0o100644 << 16
                    with raw.open(member, "r") as source_handle:
                        with out.open(info, "w", force_zip64=True) as target:
                            shutil.copyfileobj(
                                source_handle,
                                target,
                                length=1024 * 1024,
                            )

        # The normal package parser performs the authoritative manifest checks
        # again and the normal ingest path handles trusted supersession.
        result = runtime.process_source(package_path, assume_settled=True)
        repaired_job = result["job"]
        runtime.STORE.event(
            job_id=repaired_job["id"],
            event_type="LEARNING_THOR_SPLIT_PACKAGE_REPAIRED",
            detail={
                "repair_id": repair_id,
                "raw_project_job_id": raw_job["id"],
                "control_job_ids": [
                    job["id"] for job in controls.values()
                ],
                "verified_raw_files": inspection["actual_raw_files"],
                "deduplicated": bool(result.get("deduplicated")),
            },
        )
        return {
            "ok": True,
            "schema": "MSC-LT-SPLIT-PACKAGE-REPAIR-1.0",
            "inspection": inspection,
            "repair_id": repair_id,
            "deduplicated": bool(result.get("deduplicated")),
            "job": repaired_job,
            "authoritative_write_performed": False,
        }
    finally:
        shutil.rmtree(repair_root, ignore_errors=True)
