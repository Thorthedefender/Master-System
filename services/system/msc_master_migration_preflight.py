"""PR37-382 offline historical master.db schema inventory.

Supplied standalone SQLite bytes only. No filesystem, migration application,
runtime initialization, or authorization. Registry compatibility is not a
complete data-integrity or live-host determination.
"""
from contextlib import closing
import sqlite3

from services.system.msc_master_startup_migrations import (
    BASE, CHECKPOINT, MigrationError, _CATALOG, _read_checkpoints, _signature,
    _table_name, ordered_steps,
)

SCHEMA = "MSC-MASTER-MIGRATION-PREFLIGHT-1.0"
MAX_SNAPSHOT_BYTES = 64 * 1024 * 1024


def _result(status, rows=(), *, reason=None, order=(), checkpoint_present=None):
    return {"schema": SCHEMA, "status": status, "reason": reason,
            "tables": list(rows), "ordered_migrations": list(order),
            "checkpoint_present": checkpoint_present,
            "supplied_snapshot_only": True, "migration_performed": False,
            "live_host_verified": False, "grants_authority": False}


def review_historical_snapshot(snapshot, targets):
    """Check declared legacy table/column/key signatures and exact row counts.

    An absent base table is a held legacy prerequisite; absent later
    uncheckpointed tables are planned creations. No active database is opened.
    """
    if (type(snapshot) is not bytes or not 1 <= len(snapshot) <= MAX_SNAPSHOT_BYTES
            or not snapshot.startswith(b"SQLite format 3\x00")):
        return _result("held", reason="invalid_snapshot")
    if (type(targets) is not tuple or not targets or len(targets) > len(_CATALOG)
            or any(type(key) is not str or key not in _CATALOG for key in targets)
            or len(set(targets)) != len(targets)):
        return _result("held", reason="invalid_targets")
    plan = ordered_steps(targets)
    order = tuple(step.migration_id for step in plan)
    rows = []
    checkpoint_present = None
    try:
        with closing(sqlite3.connect(":memory:")) as reference, closing(sqlite3.connect(":memory:")) as source:
            reference.execute(CHECKPOINT)
            for step in ordered_steps(tuple(_CATALOG)):
                for statement in step.statements:
                    reference.execute(statement)
            source.deserialize(snapshot)
            source.execute("PRAGMA trusted_schema=OFF")
            source.execute("PRAGMA query_only=ON")
            source.execute("BEGIN")
            def object_kind(name):
                return source.execute("SELECT type FROM sqlite_master WHERE name=?", (name,)).fetchone()
            checkpoint_present = object_kind("master_startup_migration") is not None
            if checkpoint_present:
                try:
                    _read_checkpoints(source, reference)
                except MigrationError:
                    return _result("held", reason="invalid_checkpoint_or_applied_schema",
                                   order=order, checkpoint_present=True)
            for step in plan:
                for statement in step.statements:
                    table = _table_name(statement)
                    obj = object_kind(table)
                    if obj is None:
                        state = "required_legacy_table_missing" if step.migration_id == BASE else "planned_creation"
                        rows.append({"table": table, "state": state, "row_count": None,
                                     "columns_match": None, "required_unique_keys_match": None,
                                     "foreign_keys_match": None})
                        continue
                    if obj[0] != "table":
                        rows.append({"table": table, "state": "wrong_object_type", "row_count": None,
                                     "columns_match": False, "required_unique_keys_match": None,
                                     "foreign_keys_match": None})
                        continue
                    actual, expected = _signature(source, table), _signature(reference, table)
                    columns = actual[0] == expected[0]
                    unique = expected[1] <= actual[1]
                    foreign = actual[2] == expected[2]
                    # Count only the fixed registry table, not caller-provided names.
                    count = source.execute(f'SELECT count(*) FROM "{table}"').fetchone()[0]
                    rows.append({"table": table, "state": "registry_compatible" if columns and unique and foreign else "schema_mismatch",
                                 "row_count": count, "columns_match": columns,
                                 "required_unique_keys_match": unique, "foreign_keys_match": foreign})
    except (sqlite3.Error, AttributeError, ValueError, OverflowError):
        return _result("held", reason="snapshot_review_unavailable", order=order,
                       checkpoint_present=checkpoint_present)
    held = any(row["state"] not in {"registry_compatible", "planned_creation"} for row in rows)
    return _result("held" if held else "inventory_reviewed", rows,
                   reason="legacy_prerequisite_mismatch" if held else None,
                   order=order, checkpoint_present=checkpoint_present)
