#!/usr/bin/env python3
"""Controlled round-scoped reset for MSC ingest and ingest-derived test state.

This tool is intentionally not exposed through the MSC UI.  It is for owner
maintenance when ingest state must be rebuilt from a clean baseline.

Default mode is preview-only.  Destructive execution requires BOTH:
  --apply
  --confirm RESET-INGEST
"""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import os
import shutil
import sqlite3
from pathlib import Path
from typing import Any


CONFIRM_TOKEN = "RESET-INGEST"


def utc_stamp() -> str:
    return dt.datetime.now(dt.timezone.utc).strftime("%Y%m%dT%H%M%SZ")


def _sqlite_counts(path: Path, tables: list[str]) -> dict[str, int | None]:
    if not path.is_file():
        return {table: None for table in tables}
    counts: dict[str, int | None] = {}
    with sqlite3.connect(path) as con:
        for table in tables:
            try:
                counts[table] = int(
                    con.execute(f'SELECT COUNT(*) FROM "{table}"').fetchone()[0]
                )
            except sqlite3.Error:
                counts[table] = None
    return counts


def _tree_inventory(root: Path) -> dict[str, Any]:
    if not root.exists():
        return {"exists": False, "files": 0, "bytes": 0}
    files = 0
    total = 0
    for path in root.rglob("*"):
        if not path.is_file() or path.is_symlink():
            continue
        try:
            size = int(path.stat().st_size)
        except OSError:
            continue
        files += 1
        total += size
    return {"exists": True, "files": files, "bytes": total}


def snapshot_state(data_root: Path) -> dict[str, Any]:
    ingest_root = data_root / "ingest"
    ingest_data = ingest_root / "data"
    ingest_db = ingest_data / "ingest.sqlite3"
    learning_db = data_root / "master" / "learning-fabric.sqlite3"
    sandbox_db = data_root / "receipt-sandbox" / "receipts.sqlite3"

    learning_ingest_sources = None
    learning_total_sources = None
    learning_observations_from_ingest = None
    if learning_db.is_file():
        with sqlite3.connect(learning_db) as con:
            con.execute("PRAGMA foreign_keys=ON")
            try:
                learning_ingest_sources = int(
                    con.execute(
                        "SELECT COUNT(*) FROM sources WHERE source_kind='ingest_artifact'"
                    ).fetchone()[0]
                )
                learning_total_sources = int(
                    con.execute("SELECT COUNT(*) FROM sources").fetchone()[0]
                )
                learning_observations_from_ingest = int(
                    con.execute(
                        """
                        SELECT COUNT(*)
                        FROM observations o
                        JOIN sources s ON s.source_id=o.source_id
                        WHERE s.source_kind='ingest_artifact'
                        """
                    ).fetchone()[0]
                )
            except sqlite3.Error:
                pass

    return {
        "data_root": str(data_root),
        "ingest": {
            "db": str(ingest_db),
            "counts": _sqlite_counts(
                ingest_db,
                ["jobs", "artifacts", "audit_events", "review_decisions", "delivery_attempts"],
            ),
            "staged": _tree_inventory(ingest_data / "staged"),
            "source_archive": _tree_inventory(ingest_data / "source-archive"),
            "incoming": _tree_inventory(ingest_data / "incoming"),
            "folder_batches": _tree_inventory(ingest_data / "incoming-folder-batches"),
            "legacy_staging_mount": _tree_inventory(ingest_root / "staging"),
        },
        "learning": {
            "db": str(learning_db),
            "total_sources": learning_total_sources,
            "ingest_artifact_sources": learning_ingest_sources,
            "ingest_artifact_observations": learning_observations_from_ingest,
        },
        "receipt_sandbox": {
            "db": str(sandbox_db),
            "counts": _sqlite_counts(sandbox_db, ["receipts"]),
        },
    }


def backup_sqlite(source: Path, destination: Path) -> bool:
    if not source.is_file():
        return False
    destination.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(source) as src, sqlite3.connect(destination) as dst:
        src.backup(dst)
    return True


def write_inventory(root: Path, destination: Path) -> None:
    rows: list[dict[str, Any]] = []
    if root.exists():
        for path in sorted(root.rglob("*"), key=lambda p: p.as_posix()):
            if not path.is_file() or path.is_symlink():
                continue
            try:
                stat = path.stat()
            except OSError:
                continue
            rows.append(
                {
                    "relative_path": path.relative_to(root).as_posix(),
                    "size_bytes": int(stat.st_size),
                    "mtime_ns": int(stat.st_mtime_ns),
                }
            )
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(
        json.dumps(rows, indent=2, sort_keys=True),
        encoding="utf-8",
    )


def _file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        while True:
            chunk = stream.read(1024 * 1024)
            if not chunk:
                break
            digest.update(chunk)
    return digest.hexdigest()


def write_backup_manifest(backup: Path) -> dict[str, Any]:
    files: list[dict[str, Any]] = []
    for path in sorted(backup.rglob("*"), key=lambda item: item.as_posix()):
        if not path.is_file() or path.name == "backup-manifest.json":
            continue
        files.append(
            {
                "relative_path": path.relative_to(backup).as_posix(),
                "size_bytes": int(path.stat().st_size),
                "sha256": _file_sha256(path),
            }
        )
    manifest = {
        "schema": "MSC-INGEST-RESET-BACKUP-1.0",
        "created_at_utc": dt.datetime.now(dt.timezone.utc).isoformat(),
        "files": files,
    }
    (backup / "backup-manifest.json").write_text(
        json.dumps(manifest, indent=2, sort_keys=True),
        encoding="utf-8",
    )
    return manifest


def _remove_sqlite_files(path: Path) -> None:
    for candidate in (path, Path(str(path) + "-wal"), Path(str(path) + "-shm")):
        try:
            candidate.unlink()
        except FileNotFoundError:
            pass


def _clear_dir(path: Path) -> None:
    if path.exists():
        shutil.rmtree(path)
    path.mkdir(parents=True, exist_ok=True)


def purge_ingest_derived_learning(learning_db: Path) -> dict[str, int]:
    if not learning_db.is_file():
        return {
            "sources_deleted": 0,
            "source_people_deleted": 0,
            "observations_deleted": 0,
            "reviews_deleted": 0,
        }

    with sqlite3.connect(learning_db) as con:
        con.execute("PRAGMA foreign_keys=ON")
        source_ids = [
            str(row[0])
            for row in con.execute(
                "SELECT source_id FROM sources WHERE source_kind='ingest_artifact'"
            ).fetchall()
        ]
        if not source_ids:
            return {
                "sources_deleted": 0,
                "source_people_deleted": 0,
                "observations_deleted": 0,
                "reviews_deleted": 0,
            }

        source_placeholders = ",".join("?" for _ in source_ids)
        observation_ids = [
            str(row[0])
            for row in con.execute(
                f"SELECT observation_id FROM observations WHERE source_id IN ({source_placeholders})",
                tuple(source_ids),
            ).fetchall()
        ]

        reviews_deleted = 0
        if observation_ids:
            observation_placeholders = ",".join("?" for _ in observation_ids)
            reviews_deleted = int(
                con.execute(
                    f"DELETE FROM observation_reviews WHERE observation_id IN ({observation_placeholders})",
                    tuple(observation_ids),
                ).rowcount
                or 0
            )

        observations_deleted = int(
            con.execute(
                f"DELETE FROM observations WHERE source_id IN ({source_placeholders})",
                tuple(source_ids),
            ).rowcount
            or 0
        )
        source_people_deleted = int(
            con.execute(
                f"DELETE FROM source_people WHERE source_id IN ({source_placeholders})",
                tuple(source_ids),
            ).rowcount
            or 0
        )
        sources_deleted = int(
            con.execute(
                f"DELETE FROM sources WHERE source_id IN ({source_placeholders})",
                tuple(source_ids),
            ).rowcount
            or 0
        )
        con.commit()
        try:
            con.execute("PRAGMA wal_checkpoint(TRUNCATE)")
            con.execute("VACUUM")
        except sqlite3.Error:
            pass
    return {
        "sources_deleted": sources_deleted,
        "source_people_deleted": source_people_deleted,
        "observations_deleted": observations_deleted,
        "reviews_deleted": reviews_deleted,
    }


def clear_receipt_sandbox(sandbox_db: Path) -> int:
    if not sandbox_db.is_file():
        return 0
    with sqlite3.connect(sandbox_db) as con:
        count = int(con.execute("SELECT COUNT(*) FROM receipts").fetchone()[0])
        con.execute("DELETE FROM receipts")
        try:
            con.execute("DELETE FROM sqlite_sequence WHERE name='receipts'")
        except sqlite3.Error:
            pass
        con.commit()
        try:
            con.execute("PRAGMA wal_checkpoint(TRUNCATE)")
            con.execute("VACUUM")
        except sqlite3.Error:
            pass
        return count


def clear_ingest_notification_dedupe(master_root: Path) -> int:
    path = master_root / "notification-fabric.json"
    if not path.is_file():
        return 0
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError, UnicodeError):
        return 0
    dedupe = data.get("dedupe")
    if not isinstance(dedupe, dict):
        return 0
    keys = [key for key in dedupe if str(key).startswith("ingest.job.")]
    if not keys:
        return 0
    for key in keys:
        dedupe.pop(key, None)
    temp = path.with_suffix(path.suffix + ".tmp")
    temp.write_text(json.dumps(data, indent=2, sort_keys=True), encoding="utf-8")
    os.replace(temp, path)
    return len(keys)


def apply_reset(
    data_root: Path,
    *,
    backup_root: Path | None = None,
    backup_payload: bool = False,
    reset_receipt_sandbox: bool = True,
) -> dict[str, Any]:
    data_root = data_root.resolve()
    ingest_root = data_root / "ingest"
    ingest_data = ingest_root / "data"
    ingest_db = ingest_data / "ingest.sqlite3"
    learning_db = data_root / "master" / "learning-fabric.sqlite3"
    sandbox_db = data_root / "receipt-sandbox" / "receipts.sqlite3"
    master_root = data_root / "master"

    before = snapshot_state(data_root)
    backup = backup_root or (data_root / "round-backups" / f"ingest-reset-{utc_stamp()}")
    backup.mkdir(parents=True, exist_ok=False)

    (backup / "before.json").write_text(
        json.dumps(before, indent=2, sort_keys=True),
        encoding="utf-8",
    )
    backup_sqlite(ingest_db, backup / "ingest.sqlite3")
    backup_sqlite(learning_db, backup / "learning-fabric.sqlite3")
    if reset_receipt_sandbox:
        backup_sqlite(sandbox_db, backup / "receipts.sqlite3")
    notification_state = master_root / "notification-fabric.json"
    if notification_state.is_file():
        shutil.copy2(notification_state, backup / "notification-fabric.json")

    write_inventory(ingest_data / "staged", backup / "staged-inventory.json")
    write_inventory(
        ingest_data / "source-archive",
        backup / "source-archive-inventory.json",
    )
    write_inventory(
        ingest_data / "incoming-folder-batches",
        backup / "folder-batches-inventory.json",
    )

    if backup_payload:
        payload = backup / "payload"
        for name in ("staged", "source-archive", "incoming", "incoming-folder-batches"):
            source = ingest_data / name
            if source.exists():
                shutil.copytree(source, payload / name, dirs_exist_ok=True)

    learning_result = purge_ingest_derived_learning(learning_db)
    receipts_deleted = (
        clear_receipt_sandbox(sandbox_db) if reset_receipt_sandbox else 0
    )
    notification_keys_cleared = clear_ingest_notification_dedupe(master_root)

    _remove_sqlite_files(ingest_db)
    for name in ("staged", "source-archive", "incoming", "incoming-folder-batches"):
        _clear_dir(ingest_data / name)
    # Older compose revisions mounted /ingest/staging separately even though
    # current ingest storage lives under /ingest/data/staged.
    _clear_dir(ingest_root / "staging")

    after = snapshot_state(data_root)
    result = {
        "ok": True,
        "schema": "MSC-INGEST-ROUND-RESET-1.0",
        "backup": str(backup),
        "backup_payload": bool(backup_payload),
        "receipt_sandbox_reset": bool(reset_receipt_sandbox),
        "learning": learning_result,
        "receipt_rows_deleted": receipts_deleted,
        "notification_dedupe_keys_cleared": notification_keys_cleared,
        "before": before,
        "after": after,
        "note": (
            "ingest.sqlite3 is intentionally absent after reset; "
            "the ingest service recreates the canonical schema on restart"
        ),
    }
    (backup / "reset-result.json").write_text(
        json.dumps(result, indent=2, sort_keys=True),
        encoding="utf-8",
    )
    result["backup_manifest"] = write_backup_manifest(backup)
    return result


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Preview or apply the round-scoped MSC ingest reset."
    )
    parser.add_argument(
        "--data-root",
        default="/msc-data",
        help="MSC_DATA_ROOT mounted into this maintenance process.",
    )
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--confirm", default="")
    parser.add_argument(
        "--backup-payload",
        action="store_true",
        help="Also copy staged/source-archive/temp bytes into the backup.",
    )
    parser.add_argument(
        "--keep-receipt-sandbox",
        action="store_true",
        help="Leave the non-authoritative receipt sandbox untouched.",
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    data_root = Path(args.data_root)
    if not data_root.is_dir():
        raise SystemExit(f"MSC data root does not exist: {data_root}")

    if not args.apply:
        print(
            json.dumps(
                {
                    "ok": True,
                    "mode": "preview",
                    "required_confirmation": CONFIRM_TOKEN,
                    "state": snapshot_state(data_root),
                },
                indent=2,
                sort_keys=True,
            )
        )
        return 0

    if args.confirm != CONFIRM_TOKEN:
        raise SystemExit(
            f"destructive reset requires --confirm {CONFIRM_TOKEN}"
        )

    result = apply_reset(
        data_root,
        backup_payload=bool(args.backup_payload),
        reset_receipt_sandbox=not bool(args.keep_receipt_sandbox),
    )
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
