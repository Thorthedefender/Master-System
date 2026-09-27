#!/usr/bin/env python3
from __future__ import annotations

import argparse
import datetime as dt
import json
import shutil
import sqlite3
from pathlib import Path
from typing import Any


CONFIRM_PHRASE = "RESET-INGEST"


def utc_stamp() -> str:
    return dt.datetime.now(dt.timezone.utc).strftime("%Y%m%dT%H%M%SZ")


def path_size(path: Path) -> int:
    if not path.exists():
        return 0
    if path.is_file():
        return int(path.stat().st_size)
    total = 0
    for item in path.rglob("*"):
        try:
            if item.is_file() and not item.is_symlink():
                total += int(item.stat().st_size)
        except OSError:
            pass
    return total


def table_exists(c: sqlite3.Connection, table: str) -> bool:
    row = c.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?",
        (table,),
    ).fetchone()
    return row is not None


def learning_ingest_counts(db_path: Path) -> dict[str, int]:
    counts = {
        "sources": 0,
        "source_people": 0,
        "observations": 0,
        "reviews": 0,
        "training_candidates": 0,
        "training_reviews": 0,
    }
    if not db_path.is_file():
        return counts
    c = sqlite3.connect(db_path)
    try:
        c.row_factory = sqlite3.Row
        if not table_exists(c, "sources"):
            return counts
        counts["sources"] = int(
            c.execute(
                "SELECT COUNT(*) FROM sources WHERE source_kind='ingest_artifact'"
            ).fetchone()[0]
        )
        if not counts["sources"]:
            return counts
        if table_exists(c, "source_people"):
            counts["source_people"] = int(
                c.execute(
                    """
                    SELECT COUNT(*) FROM source_people
                    WHERE source_id IN (
                        SELECT source_id FROM sources
                        WHERE source_kind='ingest_artifact'
                    )
                    """
                ).fetchone()[0]
            )
        if table_exists(c, "observations"):
            counts["observations"] = int(
                c.execute(
                    """
                    SELECT COUNT(*) FROM observations
                    WHERE source_id IN (
                        SELECT source_id FROM sources
                        WHERE source_kind='ingest_artifact'
                    )
                    """
                ).fetchone()[0]
            )
        if table_exists(c, "observation_reviews") and table_exists(c, "observations"):
            counts["reviews"] = int(
                c.execute(
                    """
                    SELECT COUNT(*) FROM observation_reviews
                    WHERE observation_id IN (
                        SELECT observation_id FROM observations
                        WHERE source_id IN (
                            SELECT source_id FROM sources
                            WHERE source_kind='ingest_artifact'
                        )
                    )
                    """
                ).fetchone()[0]
            )
        if table_exists(c, "training_candidates") and table_exists(c, "observations"):
            counts["training_candidates"] = int(
                c.execute(
                    """
                    SELECT COUNT(*) FROM training_candidates
                    WHERE observation_id IN (
                        SELECT observation_id FROM observations
                        WHERE source_id IN (
                            SELECT source_id FROM sources
                            WHERE source_kind='ingest_artifact'
                        )
                    )
                    """
                ).fetchone()[0]
            )
        if (
            table_exists(c, "training_candidate_reviews")
            and table_exists(c, "training_candidates")
            and table_exists(c, "observations")
        ):
            counts["training_reviews"] = int(
                c.execute(
                    """
                    SELECT COUNT(*) FROM training_candidate_reviews
                    WHERE observation_id IN (
                        SELECT observation_id FROM observations
                        WHERE source_id IN (
                            SELECT source_id FROM sources
                            WHERE source_kind='ingest_artifact'
                        )
                    )
                    """
                ).fetchone()[0]
            )
        return counts
    finally:
        c.close()

def identity_ingest_counts(db_path: Path) -> dict[str, int]:
    counts = {"mentions": 0, "mention_events": 0}
    if not db_path.is_file():
        return counts
    c = sqlite3.connect(db_path)
    try:
        c.row_factory = sqlite3.Row
        if not table_exists(c, "person_mentions"):
            return counts
        counts["mentions"] = int(
            c.execute(
                """
                SELECT COUNT(*) FROM person_mentions
                WHERE source_kind='ingest_artifact'
                """
            ).fetchone()[0]
        )
        if (
            counts["mentions"]
            and table_exists(c, "person_mention_events")
        ):
            counts["mention_events"] = int(
                c.execute(
                    """
                    SELECT COUNT(*) FROM person_mention_events
                    WHERE mention_id IN (
                        SELECT mention_id FROM person_mentions
                        WHERE source_kind='ingest_artifact'
                    )
                    """
                ).fetchone()[0]
            )
        return counts
    finally:
        c.close()


def purge_identity_ingest_mentions(db_path: Path) -> dict[str, int]:
    before = identity_ingest_counts(db_path)
    if not db_path.is_file() or before["mentions"] == 0:
        return before
    c = sqlite3.connect(db_path)
    try:
        c.execute("PRAGMA foreign_keys=ON")
        c.execute("BEGIN IMMEDIATE")
        if table_exists(c, "person_mention_events"):
            c.execute(
                """
                DELETE FROM person_mention_events
                WHERE mention_id IN (
                    SELECT mention_id FROM person_mentions
                    WHERE source_kind='ingest_artifact'
                )
                """
            )
        c.execute(
            """
            DELETE FROM person_mentions
            WHERE source_kind='ingest_artifact'
            """
        )
        c.commit()
    except Exception:
        c.rollback()
        raise
    finally:
        c.close()
    return before


def memory_ingest_counts(db_path: Path) -> dict[str, int]:
    counts = {"memories": 0, "links": 0, "events": 0}
    if not db_path.is_file():
        return counts
    c = sqlite3.connect(db_path)
    try:
        c.row_factory = sqlite3.Row
        if not table_exists(c, "memories"):
            return counts
        counts["memories"] = int(
            c.execute(
                """
                SELECT COUNT(*) FROM memories
                WHERE source_kind='ingest_artifact'
                """
            ).fetchone()[0]
        )
        if not counts["memories"]:
            return counts
        if table_exists(c, "memory_links"):
            counts["links"] = int(
                c.execute(
                    """
                    SELECT COUNT(*) FROM memory_links
                    WHERE source_id IN (
                        SELECT memory_id FROM memories
                        WHERE source_kind='ingest_artifact'
                    )
                    OR target_id IN (
                        SELECT memory_id FROM memories
                        WHERE source_kind='ingest_artifact'
                    )
                    """
                ).fetchone()[0]
            )
        if table_exists(c, "memory_events"):
            counts["events"] = int(
                c.execute(
                    """
                    SELECT COUNT(*) FROM memory_events
                    WHERE memory_id IN (
                        SELECT memory_id FROM memories
                        WHERE source_kind='ingest_artifact'
                    )
                    """
                ).fetchone()[0]
            )
        return counts
    finally:
        c.close()


def purge_memory_ingest_provenance(db_path: Path) -> dict[str, int]:
    before = memory_ingest_counts(db_path)
    if not db_path.is_file() or before["memories"] == 0:
        return before

    c = sqlite3.connect(db_path)
    try:
        c.execute("PRAGMA foreign_keys=ON")
        c.execute("BEGIN IMMEDIATE")
        if table_exists(c, "memory_events"):
            c.execute(
                """
                DELETE FROM memory_events
                WHERE memory_id IN (
                    SELECT memory_id FROM memories
                    WHERE source_kind='ingest_artifact'
                )
                """
            )
        if table_exists(c, "memory_links"):
            c.execute(
                """
                DELETE FROM memory_links
                WHERE source_id IN (
                    SELECT memory_id FROM memories
                    WHERE source_kind='ingest_artifact'
                )
                OR target_id IN (
                    SELECT memory_id FROM memories
                    WHERE source_kind='ingest_artifact'
                )
                """
            )
        c.execute(
            "DELETE FROM memories WHERE source_kind='ingest_artifact'"
        )
        c.commit()
    except Exception:
        c.rollback()
        raise
    finally:
        c.close()
    return before


def backup_sqlite(source: Path, destination: Path) -> None:
    destination.parent.mkdir(parents=True, exist_ok=True)
    src = sqlite3.connect(f"file:{source}?mode=ro", uri=True)
    dst = sqlite3.connect(destination)
    try:
        src.backup(dst)
        dst.commit()
    finally:
        dst.close()
        src.close()


def purge_learning_ingest_sources(db_path: Path) -> dict[str, int]:
    before = learning_ingest_counts(db_path)
    if not db_path.is_file() or before["sources"] == 0:
        return before

    c = sqlite3.connect(db_path)
    try:
        c.execute("PRAGMA foreign_keys=ON")
        c.execute("BEGIN IMMEDIATE")
        if table_exists(c, "observation_reviews") and table_exists(c, "observations"):
            c.execute(
                """
                DELETE FROM observation_reviews
                WHERE observation_id IN (
                    SELECT observation_id FROM observations
                    WHERE source_id IN (
                        SELECT source_id FROM sources
                        WHERE source_kind='ingest_artifact'
                    )
                )
                """
            )
        if table_exists(c, "observations"):
            c.execute(
                """
                DELETE FROM observations
                WHERE source_id IN (
                    SELECT source_id FROM sources
                    WHERE source_kind='ingest_artifact'
                )
                """
            )
        if table_exists(c, "source_people"):
            c.execute(
                """
                DELETE FROM source_people
                WHERE source_id IN (
                    SELECT source_id FROM sources
                    WHERE source_kind='ingest_artifact'
                )
                """
            )
        c.execute("DELETE FROM sources WHERE source_kind='ingest_artifact'")
        c.commit()
    except Exception:
        c.rollback()
        raise
    finally:
        c.close()
    return before


def build_plan(data_root: Path, quarantine_root: Path, stamp: str) -> dict[str, Any]:
    learning_db = data_root / "master" / "learning-fabric.sqlite3"
    memory_db = data_root / "master" / "memory-fabric.sqlite3"
    identity_db = data_root / "master" / "human-identity.sqlite3"
    system_db = data_root / "master" / "system-registry.sqlite3"
    projection_db = data_root / "master" / "ingest-projections.sqlite3"
    targets = {
        "ingest_data": data_root / "ingest" / "data",
        "ingest_legacy_staging": data_root / "ingest" / "staging",
        "receipt_sandbox": data_root / "receipt-sandbox",
        "ingest_projection_db": projection_db,
        "ingest_projection_wal": Path(str(projection_db) + "-wal"),
        "ingest_projection_shm": Path(str(projection_db) + "-shm"),
        "system_registry_db": system_db,
        "system_registry_wal": Path(str(system_db) + "-wal"),
        "system_registry_shm": Path(str(system_db) + "-shm"),
    }
    quarantine = quarantine_root / stamp
    return {
        "schema": "MSC-INGEST-RESET-PLAN-1.0",
        "stamp": stamp,
        "data_root": str(data_root),
        "quarantine_dir": str(quarantine),
        "targets": {
            name: {
                "path": str(path),
                "exists": path.exists(),
                "size_bytes": path_size(path),
            }
            for name, path in targets.items()
        },
        "learning": {
            "database": str(learning_db),
            "exists": learning_db.is_file(),
            "ingest_derived": learning_ingest_counts(learning_db),
        },
        "memory": {
            "database": str(memory_db),
            "exists": memory_db.is_file(),
            "ingest_derived": memory_ingest_counts(memory_db),
        },
        "identity": {
            "database": str(identity_db),
            "exists": identity_db.is_file(),
            "ingest_derived": identity_ingest_counts(identity_db),
        },
        "preserved": [
            str(data_root / "master" / "human-identity.sqlite3"),
            str(data_root / "master" / "medical-node.sqlite3"),
            str(data_root / "master" / "generation-jobs.sqlite3"),
            str(data_root / "master" / "migration-plans.sqlite3"),
            str(data_root / "connector"),
            str(data_root / "update-state"),
            str(data_root / "update-cache"),
        ],
        "drop_directory_touched": False,
    }


def apply_reset(plan: dict[str, Any]) -> dict[str, Any]:
    data_root = Path(plan["data_root"])
    quarantine = Path(plan["quarantine_dir"])
    if quarantine.exists():
        raise RuntimeError(f"quarantine directory already exists: {quarantine}")
    quarantine.mkdir(parents=True)

    moved: dict[str, str] = {}
    for name, spec in plan["targets"].items():
        source = Path(spec["path"])
        if not source.exists():
            continue
        destination = quarantine / name
        shutil.move(str(source), str(destination))
        moved[name] = str(destination)

    # Recreate only the runtime-owned empty roots. Service startup will create
    # fresh SQLite databases and runtime subdirectories beneath these.
    for path in (
        data_root / "ingest" / "data",
        data_root / "receipt-sandbox",
    ):
        path.mkdir(parents=True, exist_ok=True)

    learning_db = Path(plan["learning"]["database"])
    learning_backup = None
    purged = {
        "sources": 0,
        "source_people": 0,
        "observations": 0,
        "reviews": 0,
        "training_candidates": 0,
        "training_reviews": 0,
    }
    if learning_db.is_file():
        learning_backup = quarantine / "learning-fabric.pre-reset.sqlite3"
        backup_sqlite(learning_db, learning_backup)
        purged = purge_learning_ingest_sources(learning_db)

    memory_db = Path(plan["memory"]["database"])
    memory_backup = None
    memory_purged = {"memories": 0, "links": 0, "events": 0}
    if memory_db.is_file():
        memory_backup = quarantine / "memory-fabric.pre-reset.sqlite3"
        backup_sqlite(memory_db, memory_backup)
        memory_purged = purge_memory_ingest_provenance(memory_db)

    identity_db = Path(plan["identity"]["database"])
    identity_backup = None
    identity_purged = {"mentions": 0, "mention_events": 0}
    if identity_db.is_file():
        identity_backup = quarantine / "human-identity.pre-reset.sqlite3"
        backup_sqlite(identity_db, identity_backup)
        identity_purged = purge_identity_ingest_mentions(identity_db)

    result = {
        **plan,
        "schema": "MSC-INGEST-RESET-RESULT-1.0",
        "applied": True,
        "moved": moved,
        "learning_backup": str(learning_backup) if learning_backup else None,
        "learning_purged": purged,
        "memory_backup": str(memory_backup) if memory_backup else None,
        "memory_purged": memory_purged,
        "identity_backup": str(identity_backup) if identity_backup else None,
        "identity_purged": identity_purged,
        "finished_at_utc": dt.datetime.now(dt.timezone.utc).isoformat(),
    }
    manifest = quarantine / "reset-manifest.json"
    manifest.write_text(json.dumps(result, indent=2, sort_keys=True), encoding="utf-8")
    result["manifest"] = str(manifest)
    return result


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Plan or apply a scoped MSC ingest-state reset."
    )
    parser.add_argument("--data-root", required=True)
    parser.add_argument("--quarantine-root", required=True)
    parser.add_argument("--stamp", default="")
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--confirm", default="")
    args = parser.parse_args()

    data_root = Path(args.data_root).resolve()
    quarantine_root = Path(args.quarantine_root).resolve()
    stamp = args.stamp.strip() or utc_stamp()
    plan = build_plan(data_root, quarantine_root, stamp)

    if not args.apply:
        print(json.dumps({**plan, "applied": False}, indent=2, sort_keys=True))
        return 0

    if args.confirm != CONFIRM_PHRASE:
        raise SystemExit(
            f"refusing destructive reset: --confirm {CONFIRM_PHRASE} is required"
        )

    result = apply_reset(plan)
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
