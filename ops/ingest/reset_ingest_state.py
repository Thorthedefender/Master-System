#!/usr/bin/env python3
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import shutil
import sqlite3
import sys
from pathlib import Path
from typing import Any


CONFIRM_TOKEN = "RESET-INGEST"
SCHEMA = "MSC-INGEST-RESET-1.0"


def utc_stamp() -> str:
    return dt.datetime.now(dt.timezone.utc).strftime("%Y%m%dT%H%M%SZ")


def tree_stats(path: Path) -> dict[str, int | bool]:
    if not path.exists():
        return {"exists": False, "files": 0, "bytes": 0}
    if path.is_file():
        try:
            return {"exists": True, "files": 1, "bytes": int(path.stat().st_size)}
        except OSError:
            return {"exists": True, "files": 1, "bytes": 0}
    files = 0
    total = 0
    for item in path.rglob("*"):
        if not item.is_file():
            continue
        files += 1
        try:
            total += int(item.stat().st_size)
        except OSError:
            pass
    return {"exists": True, "files": files, "bytes": total}


def sqlite_table_counts(path: Path, tables: list[str]) -> dict[str, int]:
    if not path.is_file():
        return {}
    counts: dict[str, int] = {}
    try:
        con = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    except sqlite3.Error:
        return {}
    try:
        existing = {
            str(row[0])
            for row in con.execute(
                "SELECT name FROM sqlite_master WHERE type='table'"
            ).fetchall()
        }
        for table in tables:
            if table not in existing:
                continue
            counts[table] = int(
                con.execute(f'SELECT COUNT(*) FROM "{table}"').fetchone()[0]
            )
    finally:
        con.close()
    return counts


def learning_ingest_counts(path: Path) -> dict[str, int]:
    result = {
        "ingest_sources": 0,
        "observations": 0,
        "reviews": 0,
        "source_people": 0,
    }
    if not path.is_file():
        return result
    try:
        con = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
        con.row_factory = sqlite3.Row
        source_ids = [
            str(row["source_id"])
            for row in con.execute(
                "SELECT source_id FROM sources WHERE source_kind='ingest_artifact'"
            ).fetchall()
        ]
        result["ingest_sources"] = len(source_ids)
        if not source_ids:
            return result
        placeholders = ",".join("?" for _ in source_ids)
        obs_ids = [
            str(row["observation_id"])
            for row in con.execute(
                f"SELECT observation_id FROM observations WHERE source_id IN ({placeholders})",
                source_ids,
            ).fetchall()
        ]
        result["observations"] = len(obs_ids)
        result["source_people"] = int(
            con.execute(
                f"SELECT COUNT(*) FROM source_people WHERE source_id IN ({placeholders})",
                source_ids,
            ).fetchone()[0]
        )
        if obs_ids:
            obs_placeholders = ",".join("?" for _ in obs_ids)
            result["reviews"] = int(
                con.execute(
                    f"SELECT COUNT(*) FROM observation_reviews WHERE observation_id IN ({obs_placeholders})",
                    obs_ids,
                ).fetchone()[0]
            )
    except sqlite3.Error:
        return result
    finally:
        try:
            con.close()
        except Exception:
            pass
    return result


def backup_sqlite(source: Path, destination: Path) -> None:
    destination.parent.mkdir(parents=True, exist_ok=True)
    src = sqlite3.connect(source)
    dst = sqlite3.connect(destination)
    try:
        src.backup(dst)
        dst.commit()
    finally:
        dst.close()
        src.close()


def purge_learning_ingest_sources(path: Path) -> dict[str, int]:
    before = learning_ingest_counts(path)
    if not path.is_file() or before["ingest_sources"] == 0:
        return before
    con = sqlite3.connect(path)
    try:
        con.execute("PRAGMA foreign_keys=ON")
        con.execute("BEGIN IMMEDIATE")
        source_ids = [
            str(row[0])
            for row in con.execute(
                "SELECT source_id FROM sources WHERE source_kind='ingest_artifact'"
            ).fetchall()
        ]
        placeholders = ",".join("?" for _ in source_ids)
        obs_ids = [
            str(row[0])
            for row in con.execute(
                f"SELECT observation_id FROM observations WHERE source_id IN ({placeholders})",
                source_ids,
            ).fetchall()
        ]
        if obs_ids:
            obs_placeholders = ",".join("?" for _ in obs_ids)
            con.execute(
                f"DELETE FROM observation_reviews WHERE observation_id IN ({obs_placeholders})",
                obs_ids,
            )
            con.execute(
                f"DELETE FROM observations WHERE observation_id IN ({obs_placeholders})",
                obs_ids,
            )
        con.execute(
            f"DELETE FROM source_people WHERE source_id IN ({placeholders})",
            source_ids,
        )
        con.execute(
            f"DELETE FROM sources WHERE source_id IN ({placeholders})",
            source_ids,
        )
        con.commit()
    except Exception:
        con.rollback()
        raise
    finally:
        con.close()
    return before


def build_plan(data_root: Path, backup_root: Path | None = None) -> dict[str, Any]:
    data_root = data_root.resolve()
    backup_root = (
        backup_root.resolve()
        if backup_root
        else (data_root / "backups").resolve()
    )
    ingest_data = data_root / "ingest" / "data"
    ingest_staging = data_root / "ingest" / "staging"
    ingest_db = ingest_data / "ingest.sqlite3"
    learning_db = data_root / "master" / "learning-fabric.sqlite3"
    return {
        "schema": SCHEMA,
        "mode": "dry-run",
        "data_root": str(data_root),
        "backup_root": str(backup_root),
        "scope": {
            "ingest_data": str(ingest_data),
            "ingest_staging": str(ingest_staging),
            "learning_db": str(learning_db),
        },
        "preserved": [
            str(data_root / "master" / "human-identity.sqlite3"),
            str(data_root / "master" / "memory-fabric.sqlite3"),
            str(data_root / "master" / "medical-node.sqlite3"),
            str(data_root / "connector"),
            str(data_root / "update-state"),
            "watched drop source directory (outside MSC_DATA_ROOT/ingest)",
        ],
        "before": {
            "ingest_data": tree_stats(ingest_data),
            "ingest_staging": tree_stats(ingest_staging),
            "ingest_tables": sqlite_table_counts(
                ingest_db,
                [
                    "jobs",
                    "artifacts",
                    "events",
                    "review_decisions",
                    "delivery_attempts",
                ],
            ),
            "learning_ingest": learning_ingest_counts(learning_db),
        },
        "requirements": {
            "services_must_be_stopped": [
                "msc-ingest-node",
                "master-system",
            ],
            "apply_requires_confirm": CONFIRM_TOKEN,
            "backup_first": True,
            "destructive_scope_limited": True,
        },
    }


def apply_reset(
    data_root: Path,
    *,
    backup_root: Path | None = None,
    confirm: str,
    stamp: str | None = None,
) -> dict[str, Any]:
    if confirm != CONFIRM_TOKEN:
        raise ValueError(f"--confirm must equal {CONFIRM_TOKEN}")
    plan = build_plan(data_root, backup_root)
    root = Path(plan["data_root"])
    backup_parent = Path(plan["backup_root"])
    stamp = stamp or utc_stamp()
    backup_dir = backup_parent / f"ingest-reset-{stamp}"
    if backup_dir.exists():
        raise FileExistsError(backup_dir)
    backup_dir.mkdir(parents=True, exist_ok=False)

    ingest_data = root / "ingest" / "data"
    ingest_staging = root / "ingest" / "staging"
    learning_db = root / "master" / "learning-fabric.sqlite3"

    moved: list[dict[str, str]] = []
    for source, relative in (
        (ingest_data, Path("ingest") / "data"),
        (ingest_staging, Path("ingest") / "staging"),
    ):
        if source.exists():
            destination = backup_dir / relative
            destination.parent.mkdir(parents=True, exist_ok=True)
            os.replace(source, destination)
            moved.append({"from": str(source), "to": str(destination)})
        source.mkdir(parents=True, exist_ok=True)

    learning_backup = None
    if learning_db.is_file():
        learning_backup_path = backup_dir / "master" / "learning-fabric.sqlite3"
        backup_sqlite(learning_db, learning_backup_path)
        learning_backup = str(learning_backup_path)
        purged = purge_learning_ingest_sources(learning_db)
    else:
        purged = {
            "ingest_sources": 0,
            "observations": 0,
            "reviews": 0,
            "source_people": 0,
        }

    manifest = {
        **plan,
        "mode": "applied",
        "applied_at_utc": dt.datetime.now(dt.timezone.utc).isoformat(),
        "backup_dir": str(backup_dir),
        "moved": moved,
        "learning_backup": learning_backup,
        "learning_rows_purged": purged,
        "after": {
            "ingest_data": tree_stats(ingest_data),
            "ingest_staging": tree_stats(ingest_staging),
            "learning_ingest": learning_ingest_counts(learning_db),
        },
        "restart_expectation": (
            "Restart msc-ingest-node and master-system. The ingest node recreates "
            "the current ingest schema in the empty data directory."
        ),
    }
    manifest_path = backup_dir / "reset-manifest.json"
    manifest_path.write_text(
        json.dumps(manifest, indent=2, sort_keys=True),
        encoding="utf-8",
    )
    manifest["manifest_path"] = str(manifest_path)
    return manifest


def main() -> int:
    parser = argparse.ArgumentParser(
        description=(
            "Plan or apply a backup-first reset of MSC ingest-owned state and "
            "ingest-derived Learning Fabric provenance."
        )
    )
    parser.add_argument(
        "--data-root",
        default=os.environ.get("MSC_DATA_ROOT", "/mnt/user/appdata/msc"),
    )
    parser.add_argument("--backup-root", default=None)
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--confirm", default="")
    parser.add_argument("--stamp", default=None, help=argparse.SUPPRESS)
    args = parser.parse_args()

    try:
        if args.apply:
            result = apply_reset(
                Path(args.data_root),
                backup_root=Path(args.backup_root) if args.backup_root else None,
                confirm=args.confirm,
                stamp=args.stamp,
            )
        else:
            result = build_plan(
                Path(args.data_root),
                Path(args.backup_root) if args.backup_root else None,
            )
        print(json.dumps(result, indent=2, sort_keys=True))
        return 0
    except Exception as exc:
        print(
            json.dumps(
                {
                    "ok": False,
                    "schema": SCHEMA,
                    "error": exc.__class__.__name__,
                    "detail": str(exc),
                },
                indent=2,
                sort_keys=True,
            ),
            file=sys.stderr,
        )
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
